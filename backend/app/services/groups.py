"""Allocation group mapping, stage-gated views, and public collector workflows."""

from __future__ import annotations

import hmac
import uuid
from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor
from app.models.core import (
    Allocation,
    AllocationGroup,
    AuditLog,
    CustodyCheckpoint,
    DistributionReport,
    Donation,
    DonationItem,
    Location,
    Ngo,
    OperationalException,
    Profile,
)
from app.models.enums import (
    AllocationStatus,
    CustodyStage,
    PrimaryRole,
)
from app.schemas.donations import (
    AllocationGroupDTO,
    AllocationGroupItemDTO,
    CollectorGroupDTO,
    CollectorGroupItemDTO,
    CollectorHandoverRequest,
    CustodyCheckpointDTO,
    DistributionReportDTO,
)
from app.services.allocation import (
    derive_handover_pin,
    enforce_lazy_expiry,
    hash_handover_pin,
)
from app.services.custody import _evaluate_thermal_safety, _validate_reading
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

_CONFIRMED_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.ACCEPTED,
        AllocationStatus.COLLECTED,
        AllocationStatus.IN_TRANSIT,
        AllocationStatus.RECEIVED,
        AllocationStatus.DISTRIBUTED_REPORTED,
        AllocationStatus.SPOILED_IN_TRANSIT,
        AllocationStatus.QUARANTINED,
        AllocationStatus.DISPOSED,
        AllocationStatus.DISPUTED,
        AllocationStatus.CLOSED_REPORTED,
        AllocationStatus.REVIEWED,
    }
)

_STATUS_PRECEDENCE: tuple[AllocationStatus, ...] = (
    AllocationStatus.DISPUTED,
    AllocationStatus.SPOILED_IN_TRANSIT,
    AllocationStatus.QUARANTINED,
    AllocationStatus.DISPOSED,
    AllocationStatus.AMENDMENT_REQUESTED,
    AllocationStatus.AMENDMENT_PENDING,
    AllocationStatus.IN_TRANSIT,
    AllocationStatus.COLLECTED,
    AllocationStatus.RECEIVED,
    AllocationStatus.DISTRIBUTED_REPORTED,
    AllocationStatus.CLOSED_REPORTED,
    AllocationStatus.REVIEWED,
    AllocationStatus.ACCEPTED,
    AllocationStatus.OFFERED,
    AllocationStatus.EXPIRED,
    AllocationStatus.REJECTED,
    AllocationStatus.CANCELLED,
    AllocationStatus.REALLOCATED,
    AllocationStatus.DONOR_NO_SHOW,
    AllocationStatus.COLLECTOR_NO_SHOW,
    AllocationStatus.PICKUP_FAILED,
)

_STATUS_RANK: dict[AllocationStatus, int] = {s: i for i, s in enumerate(_STATUS_PRECEDENCE)}


def aggregate_group_status(statuses: list[AllocationStatus]) -> AllocationStatus:
    """Collapse per-item allocation statuses into one offer-level status."""
    if not statuses:
        return AllocationStatus.OFFERED
    if len(set(statuses)) == 1:
        return statuses[0]
    # Terminal group states win over active ones so an offer cannot look active after recall.
    for terminal in (
        AllocationStatus.QUARANTINED,
        AllocationStatus.DISPUTED,
        AllocationStatus.DISPOSED,
        AllocationStatus.SPOILED_IN_TRANSIT,
    ):
        if terminal in statuses:
            return terminal
    return min(statuses, key=lambda s: _STATUS_RANK.get(s, len(_STATUS_PRECEDENCE)))


def _assert_group_viewer(
    actor: AuthenticatedActor,
    group: AllocationGroup,
    donation: Donation | None,
) -> None:
    if actor.primary_role == PrimaryRole.ADMIN:
        return
    if actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id == group.ngo_id:
        return
    if (
        actor.primary_role == PrimaryRole.DONOR
        and donation is not None
        and donation.donor_user_id == actor.user_id
    ):
        return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to view this allocation offer.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


async def load_group_context(
    db: AsyncSession, group_id: uuid.UUID
) -> tuple[
    AllocationGroup,
    list[Allocation],
    Donation,
    Location | None,
    Profile | None,
    Ngo | None,
    dict[uuid.UUID, DonationItem],
    dict[uuid.UUID, DistributionReport],
]:
    """Load a group with its allocations, donation, location, donor, NGO, items, reports."""
    group = await db.scalar(select(AllocationGroup).where(AllocationGroup.id == group_id))
    if group is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation offer not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    allocations = list(
        await db.scalars(
            select(Allocation)
            .options(selectinload(Allocation.custody_checkpoints))
            .where(Allocation.group_id == group_id)
            .order_by(Allocation.id.asc())
        )
    )
    donation = await db.scalar(select(Donation).where(Donation.id == group.donation_id))
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found for this offer.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    location = await db.scalar(select(Location).where(Location.id == donation.location_id))
    donor_profile = await db.scalar(select(Profile).where(Profile.id == donation.donor_user_id))
    ngo = await db.scalar(select(Ngo).where(Ngo.id == group.ngo_id))
    item_ids = sorted({a.donation_item_id for a in allocations})
    items = (
        list(await db.scalars(select(DonationItem).where(DonationItem.id.in_(item_ids))))
        if item_ids
        else []
    )
    items_by_id = {i.id: i for i in items}
    alloc_ids = [a.id for a in allocations]
    reports = (
        list(
            await db.scalars(
                select(DistributionReport).where(DistributionReport.allocation_id.in_(alloc_ids))
            )
        )
        if alloc_ids
        else []
    )
    reports_by_alloc = {r.allocation_id: r for r in reports}
    return group, allocations, donation, location, donor_profile, ngo, items_by_id, reports_by_alloc


def build_group_dto(
    group: AllocationGroup,
    allocations: list[Allocation],
    *,
    donation: Donation | None,
    location: Location | None,
    donor_profile: Profile | None,
    ngo: Ngo | None,
    items_by_id: dict[uuid.UUID, DonationItem],
    reports_by_alloc: dict[uuid.UUID, DistributionReport],
    settings: Settings,
    include_secrets: bool,
    include_confirmed_details: bool | None = None,
) -> AllocationGroupDTO:
    """Build a stage-gated group DTO; PIN and collector token are only for donors/admins."""
    statuses = [a.status for a in allocations]
    group_status = aggregate_group_status(statuses)
    confirmed = (
        include_confirmed_details
        if include_confirmed_details is not None
        else (
            group_status in _CONFIRMED_STATUSES
            and any(a.pickup_owner_id is not None for a in allocations)
        )
    )
    first = allocations[0] if allocations else None

    item_dtos: list[AllocationGroupItemDTO] = []
    for alloc in allocations:
        item = items_by_id.get(alloc.donation_item_id)
        cps = sorted(alloc.custody_checkpoints or [], key=lambda c: c.recorded_at)
        item_dtos.append(
            AllocationGroupItemDTO(
                allocation_id=alloc.id,
                donation_item_id=alloc.donation_item_id,
                item_name=item.name if item is not None else None,
                food_category=item.food_category if item is not None else None,
                dietary_type=item.dietary_type if item is not None else None,
                allergen_tags=list(item.allergen_tags or []) if item is not None else [],
                thermal_regime=item.thermal_regime if item is not None else None,
                unit_code=alloc.unit_code,
                allocated_quantity=alloc.allocated_quantity,
                amended_quantity=alloc.amended_quantity,
                received_quantity=alloc.received_quantity,
                status=alloc.status,
                custody_checkpoints=[CustodyCheckpointDTO.model_validate(c) for c in cps],
                distribution_report=(
                    DistributionReportDTO.model_validate(reports_by_alloc[alloc.id])
                    if alloc.id in reports_by_alloc
                    else None
                ),
            )
        )

    pin = (
        derive_handover_pin(group.id, settings.handover_pin_hmac_secret)
        if include_secrets
        else None
    )

    dto = AllocationGroupDTO(
        id=group.id,
        donation_id=group.donation_id,
        donation_reference=donation.reference_code if donation is not None else None,
        ngo_id=group.ngo_id,
        ngo_name=ngo.display_name if ngo is not None else None,
        ngo_recipient_type=ngo.recipient_type if ngo is not None else None,
        status=group_status,
        handover_pin=pin,
        collector_token=group.collector_token if include_secrets else None,
        coarse_locality=location.locality if location is not None else None,
        coarse_city=location.city if location is not None else None,
        t_dispatch_min=max((a.t_dispatch_min for a in allocations), default=0),
        t_pickup_min=max((a.t_pickup_min for a in allocations), default=0),
        t_travel_min=max((a.t_travel_min for a in allocations), default=0),
        t_handover_min=max((a.t_handover_min for a in allocations), default=0),
        t_total_min=max((a.t_total_min for a in allocations), default=0),
        safety_buffer_min=max((a.safety_buffer_min for a in allocations), default=0),
        time_feasible=all(a.time_feasible for a in allocations) if allocations else True,
        response_deadline_at=(
            min(a.response_deadline_at for a in allocations) if allocations else None
        ),
        accepted_at=min(
            (a.accepted_at for a in allocations if a.accepted_at is not None), default=None
        ),
        pickup_owner_id=next(
            (a.pickup_owner_id for a in allocations if a.pickup_owner_id is not None), None
        ),
        created_at=first.created_at if first is not None else group.created_at,
        items=item_dtos,
        distribution_reports=[r for r in (reports_by_alloc.get(a.id) for a in allocations) if r],
    )
    if confirmed:
        dto.exact_address = location.address_line_1 if location is not None else None
        dto.postal_code = location.postal_code if location is not None else None
        dto.latitude = location.latitude if location is not None else None
        dto.longitude = location.longitude if location is not None else None
        dto.donor_contact_name = donor_profile.display_name if donor_profile is not None else None
        dto.donor_contact_phone = donor_profile.phone if donor_profile is not None else None
    return dto


async def get_group_dto_for_actor(
    db: AsyncSession,
    group_id: uuid.UUID,
    actor: AuthenticatedActor,
    settings: Settings | None = None,
) -> AllocationGroupDTO:
    """Return a stage-gated group DTO after viewer RBAC and lazy expiry enforcement."""
    cfg = settings or get_settings()
    (
        group,
        allocations,
        donation,
        location,
        donor_profile,
        ngo,
        items_by_id,
        reports_by_alloc,
    ) = await load_group_context(db, group_id)
    _assert_group_viewer(actor, group, donation)

    expired_any = False
    for alloc in allocations:
        if await enforce_lazy_expiry(db, alloc):
            expired_any = True
    if expired_any:
        await db.commit()
        (
            group,
            allocations,
            donation,
            location,
            donor_profile,
            ngo,
            items_by_id,
            reports_by_alloc,
        ) = await load_group_context(db, group_id)

    include_secrets = actor.primary_role in {PrimaryRole.DONOR, PrimaryRole.ADMIN}
    return build_group_dto(
        group,
        allocations,
        donation=donation,
        location=location,
        donor_profile=donor_profile,
        ngo=ngo,
        items_by_id=items_by_id,
        reports_by_alloc=reports_by_alloc,
        settings=cfg,
        include_secrets=include_secrets,
    )


async def list_group_dtos_for_donation(
    db: AsyncSession,
    donation: Donation,
    *,
    settings: Settings,
    include_secrets: bool,
    viewer_ngo_id: uuid.UUID | None = None,
    include_confirmed_details: bool | None = None,
) -> list[AllocationGroupDTO]:
    """Load allocation groups for a donation and map them to stage-gated DTOs."""
    stmt = select(AllocationGroup).where(AllocationGroup.donation_id == donation.id)
    if viewer_ngo_id is not None:
        stmt = stmt.where(AllocationGroup.ngo_id == viewer_ngo_id)
    groups = list(
        await db.scalars(stmt.order_by(AllocationGroup.created_at.asc(), AllocationGroup.id.asc()))
    )
    if not groups:
        return []

    allocations = list(
        await db.scalars(
            select(Allocation)
            .options(selectinload(Allocation.custody_checkpoints))
            .where(Allocation.donation_id == donation.id)
            .order_by(Allocation.id.asc())
        )
    )
    allocations_by_group: dict[uuid.UUID, list[Allocation]] = {}
    for alloc in allocations:
        if alloc.group_id is not None:
            allocations_by_group.setdefault(alloc.group_id, []).append(alloc)

    location = await db.scalar(select(Location).where(Location.id == donation.location_id))
    donor_profile = await db.scalar(select(Profile).where(Profile.id == donation.donor_user_id))
    ngo_ids = sorted({g.ngo_id for g in groups})
    ngos = list(await db.scalars(select(Ngo).where(Ngo.id.in_(ngo_ids)))) if ngo_ids else []
    ngos_by_id = {n.id: n for n in ngos}

    item_ids = sorted({a.donation_item_id for a in allocations})
    items = (
        list(await db.scalars(select(DonationItem).where(DonationItem.id.in_(item_ids))))
        if item_ids
        else []
    )
    items_by_id = {i.id: i for i in items}
    alloc_ids = [a.id for a in allocations]
    reports = (
        list(
            await db.scalars(
                select(DistributionReport).where(DistributionReport.allocation_id.in_(alloc_ids))
            )
        )
        if alloc_ids
        else []
    )
    reports_by_alloc = {r.allocation_id: r for r in reports}

    result: list[AllocationGroupDTO] = []
    for group in groups:
        group_allocs = allocations_by_group.get(group.id, [])
        result.append(
            build_group_dto(
                group,
                group_allocs,
                donation=donation,
                location=location,
                donor_profile=donor_profile,
                ngo=ngos_by_id.get(group.ngo_id),
                items_by_id=items_by_id,
                reports_by_alloc=reports_by_alloc,
                settings=settings,
                include_secrets=include_secrets,
                include_confirmed_details=include_confirmed_details,
            )
        )
    return result


def _assert_collector_row(
    actor: AuthenticatedActor, group: AllocationGroup, donation: Donation
) -> None:
    if actor.primary_role == PrimaryRole.ADMIN:
        return
    if actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id == group.ngo_id:
        return
    if actor.primary_role == PrimaryRole.DONOR and donation.donor_user_id == actor.user_id:
        return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to act on this allocation offer.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


async def group_for_actor(
    db: AsyncSession, group_id: uuid.UUID, actor: AuthenticatedActor
) -> tuple[
    AllocationGroup,
    list[Allocation],
    Donation,
    Location | None,
    Profile | None,
    Ngo | None,
    dict[uuid.UUID, DonationItem],
    dict[uuid.UUID, DistributionReport],
]:
    """Load a group context and enforce that the actor may act on it."""
    ctx = await load_group_context(db, group_id)
    group, _allocs, donation = ctx[0], ctx[1], ctx[2]
    _assert_collector_row(actor, group, donation)
    return ctx


# ---------------------------------------------------------------------------
# Public collector token endpoints
# ---------------------------------------------------------------------------


async def load_collector_group(
    db: AsyncSession, token: str
) -> tuple[
    AllocationGroup,
    list[Allocation],
    Donation,
    Location | None,
    Profile | None,
    Ngo | None,
    dict[uuid.UUID, DonationItem],
]:
    """Resolve a collector token in constant time and return only its own group context."""
    if not token or len(token) < 20:
        raise AppError(
            code="NOT_FOUND",
            message="Collector link not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    group = await db.scalar(select(AllocationGroup).where(AllocationGroup.collector_token == token))
    if group is None:
        raise AppError(
            code="NOT_FOUND",
            message="Collector link not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not hmac.compare_digest(group.collector_token, token):
        raise AppError(
            code="NOT_FOUND",
            message="Collector link not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    allocations = list(
        await db.scalars(
            select(Allocation)
            .options(selectinload(Allocation.custody_checkpoints))
            .where(Allocation.group_id == group.id)
            .order_by(Allocation.id.asc())
        )
    )
    donation = await db.scalar(select(Donation).where(Donation.id == group.donation_id))
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Collector link not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    location = await db.scalar(select(Location).where(Location.id == donation.location_id))
    donor_profile = await db.scalar(select(Profile).where(Profile.id == donation.donor_user_id))
    ngo = await db.scalar(select(Ngo).where(Ngo.id == group.ngo_id))
    item_ids = sorted({a.donation_item_id for a in allocations})
    items = (
        list(await db.scalars(select(DonationItem).where(DonationItem.id.in_(item_ids))))
        if item_ids
        else []
    )
    return group, allocations, donation, location, donor_profile, ngo, {i.id: i for i in items}


def build_collector_dto(
    group: AllocationGroup,
    allocations: list[Allocation],
    donation: Donation,
    location: Location | None,
    donor_profile: Profile | None,
    ngo: Ngo | None,
    items_by_id: dict[uuid.UUID, DonationItem],
) -> CollectorGroupDTO:
    """Build the minimal public collector view for one group only."""
    group_status = aggregate_group_status([a.status for a in allocations])
    show_contact = group_status in _CONFIRMED_STATUSES
    items: list[CollectorGroupItemDTO] = []
    for alloc in allocations:
        item = items_by_id.get(alloc.donation_item_id)
        if item is None:
            continue
        items.append(
            CollectorGroupItemDTO(
                allocation_id=alloc.id,
                item_name=item.name,
                food_category=item.food_category,
                dietary_type=item.dietary_type,
                thermal_regime=item.thermal_regime,
                unit_code=alloc.unit_code,
                allocated_quantity=alloc.allocated_quantity,
                status=alloc.status,
            )
        )
    return CollectorGroupDTO(
        group_id=group.id,
        donation_id=donation.id,
        donation_reference=donation.reference_code,
        ngo_name=ngo.display_name if ngo is not None else "",
        status=group_status,
        pickup_address=location.address_line_1 if (location and show_contact) else None,
        locality=location.locality if location is not None else None,
        city=location.city if location is not None else None,
        postal_code=location.postal_code if (location and show_contact) else None,
        latitude=location.latitude if (location and show_contact) else None,
        longitude=location.longitude if (location and show_contact) else None,
        donor_display_name=donor_profile.display_name if (donor_profile and show_contact) else None,
        donor_contact_phone=donor_profile.phone if (donor_profile and show_contact) else None,
        pickup_ready_from=donation.pickup_ready_from,
        pickup_deadline_at=donation.pickup_deadline_at,
        items=items,
    )


async def collector_verify_handover(
    db: AsyncSession,
    token: str,
    payload: CollectorHandoverRequest,
    settings: Settings | None = None,
) -> CollectorGroupDTO:
    """Verify a group PIN from a public collector link and record PICKUP checkpoints.

    The collector link never authenticates as an NGO member. Every row must be ACCEPTED
    and unexpired, and the PIN is compared against the group's stored HMAC hash.
    """
    cfg = settings or get_settings()
    (
        group,
        allocations,
        donation,
        location,
        donor_profile,
        ngo,
        items_by_id,
    ) = await load_collector_group(db, token)
    now = datetime.now(UTC)
    statuses = {a.status for a in allocations}
    if not allocations or statuses != {AllocationStatus.ACCEPTED}:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Handover PIN can only be verified when the offer is ACCEPTED.",
            status_code=status.HTTP_409_CONFLICT,
        )

    _validate_reading(payload.reading_source, payload.temperature_c)
    expected = hash_handover_pin(payload.handover_pin.strip(), cfg.handover_pin_hmac_secret)
    if not hmac.compare_digest(expected, group.handover_pin_hash):
        raise AppError(
            code="INVALID_HANDOVER_PIN",
            message="Handover PIN verification failed.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    for alloc in allocations:
        received = payload.received_quantities.get(alloc.id)
        if received is not None and received > alloc.allocated_quantity:
            raise AppError(
                code="DISTRIBUTION_EXCEEDS_RECEIVED",
                message="Received quantity cannot exceed allocated quantity.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    recorded: list[Allocation] = []
    for alloc in sorted(allocations, key=lambda a: str(a.id)):
        item = items_by_id.get(alloc.donation_item_id)
        existing_cps = sorted(alloc.custody_checkpoints or [], key=lambda c: c.recorded_at)
        checkpoint = CustodyCheckpoint(
            allocation_id=alloc.id,
            stage=CustodyStage.PICKUP,
            temperature_c=payload.temperature_c,
            reading_source=payload.reading_source,
            packaging_condition=payload.packaging_condition,
            notes=payload.notes,
            recorded_by=donation.donor_user_id,
            recorded_at=now,
        )
        db.add(checkpoint)
        alloc.status = AllocationStatus.COLLECTED
        alloc.collected_at = now
        received = payload.received_quantities.get(alloc.id)
        if received is not None:
            alloc.received_quantity = received
        if item is not None:
            spoiled, exceptions = _evaluate_thermal_safety(
                allocation=alloc,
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
                alloc.status = AllocationStatus.SPOILED_IN_TRANSIT
                db.add(
                    OperationalException(
                        reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
                        severity="P0",
                        category="COLD_CHAIN_SPOILAGE",
                        status="OPEN",
                        resource_type="ALLOCATION",
                        resource_id=alloc.id,
                        summary="Collector handover recorded thermal excursion at PICKUP.",
                    )
                )
        recorded.append(alloc)

    db.add(
        AuditLog(
            actor_id=donation.donor_user_id,
            actor_role="COLLECTOR",
            action="COLLECTOR_HANDOVER_PIN_VERIFIED",
            resource_type="ALLOCATION_GROUP",
            resource_id=group.id,
            details={
                "allocation_ids": [str(a.id) for a in allocations],
                "reading_source": payload.reading_source.value,
                "new_statuses": sorted({a.status.value for a in allocations}),
            },
        )
    )
    await db.commit()
    for alloc in allocations:
        await db.refresh(alloc)
    refreshed = await load_collector_group(db, token)
    g, alls, don, loc, prof, ng, items = refreshed
    return build_collector_dto(g, alls, don, loc, prof, ng, items)


# ---------------------------------------------------------------------------
# Group-level action helpers
# ---------------------------------------------------------------------------


def ensure_group_status(
    allocations: list[Allocation],
    allowed: set[AllocationStatus],
    action: str,
) -> None:
    """Reject a group action unless every item row is in an allowed state."""
    if not allocations or any(a.status not in allowed for a in allocations):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message=f"Allocation offer cannot be {action} from its current state.",
            status_code=status.HTTP_409_CONFLICT,
        )
