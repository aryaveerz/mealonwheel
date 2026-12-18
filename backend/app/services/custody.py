"""5-stage cold-chain custody tracking, handover PIN verification, and distribution reports."""

from __future__ import annotations

import hmac
import uuid
from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor
from app.models.core import (
    Allocation,
    AuditLog,
    CustodyCheckpoint,
    DistributionReport,
    Donation,
    DonationItem,
    Ngo,
    OperationalException,
)
from app.models.enums import (
    AllocationStatus,
    CustodyStage,
    EvidenceReviewStatus,
    PrimaryRole,
    ReadingSource,
    RecipientType,
    ThermalRegime,
)
from app.schemas.donations import (
    CustodyCheckpointCreateRequest,
    DistributionReportCreateRequest,
    HandoverVerifyRequest,
)
from app.services.allocation import hash_handover_pin
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_STAGE_ORDER: dict[CustodyStage, int] = {
    CustodyStage.DONOR_PREP: 0,
    CustodyStage.PICKUP: 1,
    CustodyStage.TRANSPORT: 2,
    CustodyStage.HANDOVER: 3,
    CustodyStage.DISTRIBUTION: 4,
}

_TERMINAL_CUSTODY_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.SPOILED_IN_TRANSIT,
        AllocationStatus.DISPOSED,
        AllocationStatus.CANCELLED,
        AllocationStatus.REJECTED,
        AllocationStatus.EXPIRED,
    }
)

_REPORTABLE_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.COLLECTED,
        AllocationStatus.IN_TRANSIT,
        AllocationStatus.RECEIVED,
        AllocationStatus.SPOILED_IN_TRANSIT,
        AllocationStatus.QUARANTINED,
    }
)

_DISPOSAL_CODES: frozenset[str] = frozenset(
    {
        "DISPOSED",
        "DISPOSED_ON_SITE",
        "COMPOSTED",
        "RETURNED_TO_DONOR",
    }
)


def _validate_reading(reading_source: ReadingSource, temperature_c: float | None) -> None:
    """Enforce explicit temperature reading rules for UNAVAILABLE vs measured sources."""
    if reading_source == ReadingSource.UNAVAILABLE and temperature_c is not None:
        raise AppError(
            code="INVALID_TEMPERATURE_READING",
            message="temperature_c must be null when reading_source is UNAVAILABLE.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if reading_source != ReadingSource.UNAVAILABLE and temperature_c is None:
        raise AppError(
            code="INVALID_TEMPERATURE_READING",
            message="temperature_c is required when reading_source is MANUAL_PROBE or LOGGER.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


def _assert_custody_actor(
    actor: AuthenticatedActor,
    allocation: Allocation,
    donation: Donation | None,
) -> None:
    if actor.primary_role == PrimaryRole.ADMIN:
        return
    if actor.ngo_id == allocation.ngo_id:
        return
    if donation is not None and donation.donor_user_id == actor.user_id:
        return
    raise AppError(
        code="FORBIDDEN",
        message="You are not authorised to record custody events for this allocation.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


def _evaluate_thermal_safety(
    *,
    allocation: Allocation,
    thermal_regime: ThermalRegime,
    stage: CustodyStage,
    temperature_c: float | None,
    previous_checkpoints: list[CustodyCheckpoint],
    recipient_type: RecipientType | None,
    notes: str | None,
    reheat_logged: bool,
) -> tuple[bool, list[OperationalException]]:
    """Evaluate FSSAI danger-zone excursions (P0) and thermal plausibility jumps (P1)."""
    exceptions: list[OperationalException] = []
    if temperature_c is None:
        return False, exceptions

    in_danger_zone = 5.0 <= temperature_c <= 60.0
    chilled_fridge_breach = (
        thermal_regime == ThermalRegime.CHILLED
        and temperature_c >= 7.0
        and (
            stage in {CustodyStage.HANDOVER, CustodyStage.DISTRIBUTION}
            or recipient_type == RecipientType.COMMUNITY_FRIDGE
        )
    )

    spoiled = False
    if (
        thermal_regime in {ThermalRegime.HOT_HOLDING, ThermalRegime.CHILLED, ThermalRegime.FROZEN}
        and in_danger_zone
    ) or chilled_fridge_breach:
        spoiled = True
        exceptions.append(
            OperationalException(
                reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
                severity="P0",
                category="COLD_CHAIN_EXCURSION",
                status="OPEN",
                resource_type="ALLOCATION",
                resource_id=allocation.id,
                summary=(
                    f"FSSAI thermal excursion ({temperature_c} C) at {stage.value} "
                    f"for {thermal_regime.value} item."
                ),
            )
        )

    prior_temps = [cp.temperature_c for cp in previous_checkpoints if cp.temperature_c is not None]
    if prior_temps:
        if thermal_regime == ThermalRegime.CHILLED:
            min_prior = min(prior_temps)
            if temperature_c - min_prior > 3.0:
                exceptions.append(
                    OperationalException(
                        reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
                        severity="P1",
                        category="THERMAL_PLAUSIBILITY_JUMP",
                        status="OPEN",
                        resource_type="ALLOCATION",
                        resource_id=allocation.id,
                        summary=(
                            f"Implausible CHILLED temperature rise from {min_prior} C "
                            f"to {temperature_c} C at {stage.value}."
                        ),
                    )
                )
        elif thermal_regime == ThermalRegime.HOT_HOLDING:
            dropped_below_60 = any(t < 60.0 for t in prior_temps)
            last_temp = prior_temps[-1]
            has_reheat_note = reheat_logged or ("reheat" in (notes or "").lower())
            if dropped_below_60 and temperature_c > last_temp and not has_reheat_note:
                exceptions.append(
                    OperationalException(
                        reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
                        severity="P1",
                        category="THERMAL_PLAUSIBILITY_JUMP",
                        status="OPEN",
                        resource_type="ALLOCATION",
                        resource_id=allocation.id,
                        summary=(
                            f"HOT_HOLDING dropped below 60 C and rose from {last_temp} C "
                            f"to {temperature_c} C without logged reheat."
                        ),
                    )
                )

    return spoiled, exceptions


async def verify_handover_pin(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    payload: HandoverVerifyRequest,
    settings: Settings | None = None,
) -> tuple[Allocation, CustodyCheckpoint]:
    """Verify the 6-digit handover PIN via constant-time HMAC and record PICKUP checkpoint."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)

    allocation = await db.scalar(
        select(Allocation).where(Allocation.id == allocation_id).with_for_update()
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    _assert_custody_actor(actor, allocation, donation)

    if allocation.status != AllocationStatus.ACCEPTED:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Handover PIN can only be verified when allocation is ACCEPTED.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not allocation.handover_pin_hash:
        raise AppError(
            code="HANDOVER_PIN_NOT_SET",
            message="Allocation does not have an active handover PIN hash.",
            status_code=status.HTTP_409_CONFLICT,
        )

    _validate_reading(payload.reading_source, payload.temperature_c)

    pin = payload.handover_pin.strip()
    expected_hash = hash_handover_pin(pin, cfg.handover_pin_hmac_secret)
    if not hmac.compare_digest(expected_hash, allocation.handover_pin_hash):
        raise AppError(
            code="INVALID_HANDOVER_PIN",
            message="Handover PIN verification failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if (
        payload.received_quantity is not None
        and payload.received_quantity > allocation.allocated_quantity
    ):
        raise AppError(
            code="DISTRIBUTION_EXCEEDS_RECEIVED",
            message="Received quantity cannot exceed allocated quantity.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    item = await db.scalar(
        select(DonationItem).where(DonationItem.id == allocation.donation_item_id)
    )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == allocation.ngo_id))
    existing_cps = list(
        await db.scalars(
            select(CustodyCheckpoint)
            .where(CustodyCheckpoint.allocation_id == allocation.id)
            .order_by(CustodyCheckpoint.recorded_at.asc())
        )
    )

    checkpoint = CustodyCheckpoint(
        allocation_id=allocation.id,
        stage=CustodyStage.PICKUP,
        temperature_c=payload.temperature_c,
        reading_source=payload.reading_source,
        packaging_condition=payload.packaging_condition,
        notes=payload.notes,
        recorded_by=actor.user_id,
        recorded_at=now,
    )
    db.add(checkpoint)

    allocation.status = AllocationStatus.COLLECTED
    allocation.collected_at = now
    if payload.received_quantity is not None:
        allocation.received_quantity = payload.received_quantity

    if item is not None:
        spoiled, exceptions = _evaluate_thermal_safety(
            allocation=allocation,
            thermal_regime=item.thermal_regime,
            stage=CustodyStage.PICKUP,
            temperature_c=payload.temperature_c,
            previous_checkpoints=existing_cps,
            recipient_type=ngo.recipient_type if ngo is not None else None,
            notes=payload.notes,
            reheat_logged=False,
        )
        for exc in exceptions:
            db.add(exc)
        if spoiled:
            allocation.status = AllocationStatus.SPOILED_IN_TRANSIT

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="HANDOVER_PIN_VERIFIED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={
                "stage": CustodyStage.PICKUP.value,
                "reading_source": payload.reading_source.value,
                "temperature_c": payload.temperature_c,
                "new_status": allocation.status.value,
            },
        )
    )

    await db.commit()
    await db.refresh(allocation)
    await db.refresh(checkpoint)
    return allocation, checkpoint


async def record_custody_checkpoint(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    payload: CustodyCheckpointCreateRequest,
    *,
    reheat_logged: bool = False,
) -> CustodyCheckpoint:
    """Append a 5-stage custody checkpoint and enforce FSSAI cold-chain & jump rules."""
    now = payload.recorded_at or datetime.now(UTC)

    allocation = await db.scalar(
        select(Allocation).where(Allocation.id == allocation_id).with_for_update()
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    _assert_custody_actor(actor, allocation, donation)

    if allocation.status in _TERMINAL_CUSTODY_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Cannot record custody checkpoints on a terminal or spoiled allocation.",
            status_code=status.HTTP_409_CONFLICT,
        )

    _validate_reading(payload.reading_source, payload.temperature_c)

    existing_cps = list(
        await db.scalars(
            select(CustodyCheckpoint)
            .where(CustodyCheckpoint.allocation_id == allocation.id)
            .order_by(CustodyCheckpoint.recorded_at.asc())
        )
    )
    if existing_cps:
        max_existing_order = max(_STAGE_ORDER[cp.stage] for cp in existing_cps)
        if _STAGE_ORDER[payload.stage] < max_existing_order:
            raise AppError(
                code="INVALID_CUSTODY_STAGE_PROGRESSION",
                message="Custody stage cannot regress behind previously recorded stages.",
                status_code=status.HTTP_409_CONFLICT,
                details={"requested_stage": payload.stage.value},
            )

    item = await db.scalar(
        select(DonationItem).where(DonationItem.id == allocation.donation_item_id)
    )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == allocation.ngo_id))

    checkpoint = CustodyCheckpoint(
        allocation_id=allocation.id,
        stage=payload.stage,
        temperature_c=payload.temperature_c,
        reading_source=payload.reading_source,
        packaging_condition=payload.packaging_condition,
        transport_mode=payload.transport_mode,
        notes=payload.notes,
        recorded_by=actor.user_id,
        recorded_at=now,
    )
    db.add(checkpoint)

    spoiled = False
    if item is not None:
        spoiled, exceptions = _evaluate_thermal_safety(
            allocation=allocation,
            thermal_regime=item.thermal_regime,
            stage=payload.stage,
            temperature_c=payload.temperature_c,
            previous_checkpoints=existing_cps,
            recipient_type=ngo.recipient_type if ngo is not None else None,
            notes=payload.notes,
            reheat_logged=reheat_logged,
        )
        for exc in exceptions:
            db.add(exc)

    if spoiled:
        allocation.status = AllocationStatus.SPOILED_IN_TRANSIT
    elif (
        payload.stage == CustodyStage.TRANSPORT
        and allocation.status == AllocationStatus.COLLECTED
    ):
        allocation.status = AllocationStatus.IN_TRANSIT
    elif payload.stage == CustodyStage.HANDOVER and allocation.status in {
        AllocationStatus.COLLECTED,
        AllocationStatus.IN_TRANSIT,
    }:
        allocation.status = AllocationStatus.RECEIVED
        allocation.received_at = now
        if allocation.received_quantity is None:
            allocation.received_quantity = allocation.allocated_quantity

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="CUSTODY_CHECKPOINT_RECORDED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={
                "stage": payload.stage.value,
                "reading_source": payload.reading_source.value,
                "temperature_c": payload.temperature_c,
                "allocation_status": allocation.status.value,
            },
        )
    )

    await db.commit()
    await db.refresh(checkpoint)
    return checkpoint


async def submit_distribution_report(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    payload: DistributionReportCreateRequest,
) -> DistributionReport:
    """Submit a distribution or verified disposal report with SUBMITTED review status."""
    allocation = await db.scalar(
        select(Allocation).where(Allocation.id == allocation_id).with_for_update()
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if actor.primary_role != PrimaryRole.ADMIN and actor.ngo_id != allocation.ngo_id:
        raise AppError(
            code="FORBIDDEN",
            message="Only the receiving NGO or an Admin may submit a distribution report.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if allocation.status not in _REPORTABLE_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Allocation is not in a reportable state for distribution or disposal.",
            status_code=status.HTTP_409_CONFLICT,
        )

    existing_report = await db.scalar(
        select(DistributionReport).where(DistributionReport.allocation_id == allocation.id)
    )
    if existing_report is not None:
        raise AppError(
            code="DISTRIBUTION_REPORT_EXISTS",
            message="A distribution report has already been submitted for this allocation.",
            status_code=status.HTTP_409_CONFLICT,
        )

    received_qty = (
        allocation.received_quantity
        if allocation.received_quantity is not None
        else allocation.allocated_quantity
    )
    total_accounted = payload.distributed_quantity + payload.unaccounted_quantity
    if total_accounted > received_qty:
        raise AppError(
            code="DISTRIBUTION_EXCEEDS_RECEIVED",
            message="Distributed plus unaccounted quantity exceeds received quantity.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details={
                "received_quantity": received_qty,
                "distributed_quantity": payload.distributed_quantity,
                "unaccounted_quantity": payload.unaccounted_quantity,
            },
        )

    report = DistributionReport(
        allocation_id=allocation.id,
        ngo_id=allocation.ngo_id,
        distributed_quantity=payload.distributed_quantity,
        unaccounted_quantity=payload.unaccounted_quantity,
        disposition_code=payload.disposition_code,
        distribution_location=payload.distribution_location,
        distributed_at=payload.distributed_at,
        review_status=EvidenceReviewStatus.SUBMITTED,
        notes=payload.notes,
        submitted_by=actor.user_id,
    )
    db.add(report)

    is_disposal = (
        allocation.status in {AllocationStatus.SPOILED_IN_TRANSIT, AllocationStatus.QUARANTINED}
        or payload.disposition_code.upper() in _DISPOSAL_CODES
    )
    allocation.status = (
        AllocationStatus.DISPOSED if is_disposal else AllocationStatus.DISTRIBUTED_REPORTED
    )

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DISTRIBUTION_REPORT_SUBMITTED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={
                "distributed_quantity": payload.distributed_quantity,
                "unaccounted_quantity": payload.unaccounted_quantity,
                "disposition_code": payload.disposition_code,
                "review_status": EvidenceReviewStatus.SUBMITTED.value,
                "allocation_status": allocation.status.value,
            },
        )
    )

    await db.commit()
    await db.refresh(report)
    return report
