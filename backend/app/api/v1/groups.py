"""Grouped NGO offer lifecycle endpoints and public collector token endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.rate_limit import rate_limit_key, rate_limiter
from app.core.security import AuthenticatedActor, require_roles
from app.models.core import (
    Allocation,
    AuditLog,
    OperationalException,
)
from app.models.enums import AllocationStatus, PrimaryRole
from app.schemas.donations import (
    AllocationGroupDTO,
    AllocationRejectRequest,
    AmendmentConfirmRequest,
    CollectorGroupDTO,
    CollectorHandoverRequest,
    CustodyCheckpointCreateRequest,
    DistributionReportDTO,
    GroupAmendmentRequest,
    GroupDistributionReportRequest,
    GroupHandoverVerifyRequest,
    GroupReceiptRequest,
    HandoverVerifyRequest,
)
from app.services.allocation import (
    accept_allocation,
    cancel_allocation,
    confirm_amendment,
    enforce_lazy_expiry,
    propose_amendment,
    reject_allocation,
)
from app.services.custody import (
    record_custody_checkpoint,
    submit_distribution_report,
    verify_handover_pin,
)
from app.services.groups import (
    build_collector_dto,
    collector_verify_handover,
    ensure_group_status,
    get_group_dto_for_actor,
    group_for_actor,
    load_collector_group,
)

router = APIRouter(prefix="/api/v1/allocation-groups", tags=["allocation-groups"])
collector_router = APIRouter(prefix="/api/v1/collector", tags=["collector"])

_REJECTABLE = {
    AllocationStatus.OFFERED,
    AllocationStatus.AMENDMENT_REQUESTED,
    AllocationStatus.AMENDMENT_PENDING,
}
_CANCELLABLE = {
    AllocationStatus.OFFERED,
    AllocationStatus.ACCEPTED,
    AllocationStatus.AMENDMENT_REQUESTED,
    AllocationStatus.AMENDMENT_PENDING,
}
_AMENDMENT_PENDING = {
    AllocationStatus.AMENDMENT_REQUESTED,
    AllocationStatus.AMENDMENT_PENDING,
}
_REPORTABLE = {
    AllocationStatus.COLLECTED,
    AllocationStatus.IN_TRANSIT,
    AllocationStatus.RECEIVED,
    AllocationStatus.SPOILED_IN_TRANSIT,
    AllocationStatus.QUARANTINED,
}
_DISPOSABLE = {
    AllocationStatus.SPOILED_IN_TRANSIT,
    AllocationStatus.QUARANTINED,
}


async def _persist_idempotency(
    db: AsyncSession,
    actor_id: uuid.UUID,
    route_key: str,
    idempotency_key: str | None,
    payload_dict: dict[str, Any],
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    if not idempotency_key:
        return
    await store_idempotency(
        db, actor_id, route_key, idempotency_key, payload_dict, response_status, response_body
    )
    await db.commit()


async def _fresh_dto(
    db: AsyncSession,
    group_id: uuid.UUID,
    actor: AuthenticatedActor,
    settings: Settings,
) -> AllocationGroupDTO:
    return await get_group_dto_for_actor(db, group_id, actor, settings)


async def _expire_group_rows(db: AsyncSession, allocations: list[Allocation]) -> bool:
    expired_any = False
    for alloc in allocations:
        if await enforce_lazy_expiry(db, alloc):
            expired_any = True
    if expired_any:
        await db.commit()
    return expired_any


@router.get("/{group_id}", response_model=AllocationGroupDTO)
async def get_allocation_group(
    group_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO:
    """Return a stage-gated grouped offer after ownership checks and lazy expiry."""
    return await get_group_dto_for_actor(db, group_id, actor, settings)


@router.post("/{group_id}/accept", response_model=AllocationGroupDTO)
async def accept_group(
    group_id: uuid.UUID,
    payload: dict[str, Any] | None = Body(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Accept every item row in a grouped offer atomically with one pickup owner."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/accept"
    payload_dict: dict[str, Any] = payload or {}
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    group, allocations, *_ = await group_for_actor(db, group_id, actor)
    if await _expire_group_rows(db, allocations):
        raise AppError(
            code="OFFER_EXPIRED",
            message="Allocation offer has expired and can no longer be accepted.",
            status_code=status.HTTP_409_CONFLICT,
        )
    ensure_group_status(
        allocations, {AllocationStatus.OFFERED, AllocationStatus.ACCEPTED}, "accepted"
    )
    for alloc in sorted(allocations, key=lambda a: a.id):
        if alloc.status == AllocationStatus.OFFERED:
            await accept_allocation(db, actor, alloc.id, pickup_owner_id=actor.user_id)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/reject", response_model=AllocationGroupDTO)
async def reject_group(
    group_id: uuid.UUID,
    payload: AllocationRejectRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Reject every item row in a grouped offer and release reserved quantities."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/reject"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    ensure_group_status(allocations, _REJECTABLE, "rejected")
    for alloc in sorted(allocations, key=lambda a: a.id):
        await reject_allocation(db, actor, alloc.id, reason_code=payload.reason_code)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/cancel", response_model=AllocationGroupDTO)
async def cancel_group(
    group_id: uuid.UUID,
    payload: AllocationRejectRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Cancel a pre-pickup grouped offer and release its reservations."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/cancel"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json") if payload is not None else {}
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    ensure_group_status(allocations, _CANCELLABLE, "cancelled")
    reason = payload.reason_code if payload is not None else "CANCELLED"
    for alloc in sorted(allocations, key=lambda a: a.id):
        await cancel_allocation(db, actor, alloc.id, reason_code=reason)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/amendment-propose", response_model=AllocationGroupDTO)
async def propose_group_amendment(
    group_id: uuid.UUID,
    payload: GroupAmendmentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Propose smaller quantities for one or more item rows in an offered group."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/amendment-propose"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    if await _expire_group_rows(db, allocations):
        raise AppError(
            code="OFFER_EXPIRED",
            message="Allocation offer has expired.",
            status_code=status.HTTP_409_CONFLICT,
        )
    ensure_group_status(allocations, {AllocationStatus.OFFERED}, "amended")
    by_id = {a.id: a for a in allocations}

    if payload.items:
        for item in payload.items:
            alloc = by_id.get(item.allocation_id)
            if alloc is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Allocation item does not belong to this offer.",
                    status_code=status.HTTP_404_NOT_FOUND,
                    details={"allocation_id": str(item.allocation_id)},
                )
            await propose_amendment(
                db, actor, alloc.id, amended_quantity=item.amended_quantity, reason=payload.reason
            )
    else:
        assert payload.amended_quantity is not None
        for alloc in sorted(allocations, key=lambda a: a.id):
            await propose_amendment(
                db,
                actor,
                alloc.id,
                amended_quantity=payload.amended_quantity,
                reason=payload.reason,
            )
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/amendment-confirm", response_model=AllocationGroupDTO)
async def confirm_group_amendment(
    group_id: uuid.UUID,
    payload: AmendmentConfirmRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Confirm or decline pending item amendments for a grouped offer."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/amendment-confirm"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    pending = [a for a in allocations if a.status in _AMENDMENT_PENDING]
    if not pending or any(
        a.status
        not in {
            AllocationStatus.OFFERED,
            AllocationStatus.ACCEPTED,
            AllocationStatus.AMENDMENT_REQUESTED,
            AllocationStatus.AMENDMENT_PENDING,
        }
        for a in allocations
    ):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Allocation offer does not have a pending amendment.",
            status_code=status.HTTP_409_CONFLICT,
        )
    for alloc in sorted(pending, key=lambda a: a.id):
        await confirm_amendment(db, actor, alloc.id, approve=payload.approve, note=payload.note)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/handover-verify", response_model=AllocationGroupDTO)
async def verify_group_handover(
    group_id: uuid.UUID,
    payload: GroupHandoverVerifyRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Verify the shared group PIN and record PICKUP checkpoints for every item row."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/handover-verify"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    ensure_group_status(allocations, {AllocationStatus.ACCEPTED}, "handover-verified")
    for alloc in sorted(allocations, key=lambda a: a.id):
        req = HandoverVerifyRequest(
            handover_pin=payload.handover_pin,
            temperature_c=payload.temperature_c,
            reading_source=payload.reading_source,
            packaging_condition=payload.packaging_condition,
            received_quantity=payload.received_quantities.get(alloc.id),
            notes=payload.notes,
        )
        await verify_handover_pin(db, actor, alloc.id, req, settings=settings)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/receipt", response_model=AllocationGroupDTO)
async def record_group_receipt(
    group_id: uuid.UUID,
    payload: GroupReceiptRequest = Body(default_factory=GroupReceiptRequest),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Record the HANDOVER custody checkpoint and received quantities for a group."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/receipt"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    ensure_group_status(
        allocations,
        {AllocationStatus.COLLECTED, AllocationStatus.IN_TRANSIT, AllocationStatus.RECEIVED},
        "received",
    )
    from app.models.enums import CustodyStage
    from app.services.custody import _validate_reading

    _validate_reading(payload.reading_source, payload.temperature_c)
    for alloc in sorted(allocations, key=lambda a: a.id):
        received = payload.received_quantities.get(alloc.id)
        if received is not None and received > alloc.allocated_quantity:
            raise AppError(
                code="DISTRIBUTION_EXCEEDS_RECEIVED",
                message="Received quantity cannot exceed allocated quantity.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        await record_custody_checkpoint(
            db,
            actor,
            alloc.id,
            CustodyCheckpointCreateRequest(
                stage=CustodyStage.HANDOVER,
                temperature_c=payload.temperature_c,
                reading_source=payload.reading_source,
                packaging_condition=payload.packaging_condition,
                transport_mode=payload.transport_mode,
                notes=payload.notes,
            ),
        )
        if received is not None:
            loaded = await db.scalar(
                select(Allocation).where(Allocation.id == alloc.id).with_for_update()
            )
            if loaded is not None:
                loaded.received_quantity = received
                await db.commit()
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/spoilage", response_model=AllocationGroupDTO)
async def report_group_spoilage(
    group_id: uuid.UUID,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Mark every row in a grouped offer as SPOILED_IN_TRANSIT with one P0 exception."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/spoilage"
    payload_dict: dict[str, Any] = {}
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    group, allocations, *_ = await group_for_actor(db, group_id, actor)
    blocked = {
        AllocationStatus.REJECTED,
        AllocationStatus.CANCELLED,
        AllocationStatus.EXPIRED,
        AllocationStatus.DISPOSED,
        AllocationStatus.DISTRIBUTED_REPORTED,
    }
    if not allocations or any(a.status in blocked for a in allocations):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Cannot report spoilage for an offer in its current terminal state.",
            status_code=status.HTTP_409_CONFLICT,
        )
    for alloc in sorted(allocations, key=lambda a: a.id):
        alloc.status = AllocationStatus.SPOILED_IN_TRANSIT
        alloc.rejection_reason = "SPOILAGE_REPORTED"
    db.add(
        OperationalException(
            reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
            severity="P0",
            category="COLD_CHAIN_SPOILAGE",
            status="OPEN",
            resource_type="ALLOCATION_GROUP",
            resource_id=group.id,
            summary=f"Spoilage reported for offer {group.id}.",
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_MARKED_SPOILED",
            resource_type="ALLOCATION_GROUP",
            resource_id=group.id,
            reason_code="SPOILAGE_REPORTED",
            details={"allocation_ids": [str(a.id) for a in allocations]},
        )
    )
    await db.commit()
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post("/{group_id}/distribution-report", response_model=list[DistributionReportDTO])
async def create_group_distribution_report(
    group_id: uuid.UUID,
    payload: GroupDistributionReportRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[DistributionReportDTO] | JSONResponse:
    """Submit per-item distribution or disposal reports for all items in a group."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/distribution-report"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    ensure_group_status(allocations, _REPORTABLE, "reported")
    by_id = {a.id: a for a in allocations}
    items_req = list(payload.items)
    if not items_req:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Provide per-item distributed quantities for a multi-item offer.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    provided_ids = {i.allocation_id for i in items_req}
    if provided_ids != set(by_id.keys()):
        raise AppError(
            code="VALIDATION_ERROR",
            message="Report must cover every allocation item exactly once.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details={
                "expected": sorted(str(i) for i in by_id),
                "received": sorted(str(i) for i in provided_ids),
            },
        )

    from app.schemas.donations import DistributionReportCreateRequest

    results: list[DistributionReportDTO] = []
    for item_req in sorted(items_req, key=lambda i: str(i.allocation_id)):
        report = await submit_distribution_report(
            db,
            actor,
            item_req.allocation_id,
            DistributionReportCreateRequest(
                distributed_quantity=item_req.distributed_quantity,
                unaccounted_quantity=item_req.unaccounted_quantity,
                disposition_code=item_req.disposition_code or payload.disposition_code,
                distribution_location=payload.distribution_location,
                distributed_at=payload.distributed_at,
                notes=payload.description,
                evidence_file_ids=payload.evidence_file_ids,
            ),
        )
        results.append(DistributionReportDTO.model_validate(report))
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        201,
        {"reports": [r.model_dump(mode="json") for r in results]},
    )
    return results


@router.post("/{group_id}/custody-checkpoints", response_model=AllocationGroupDTO)
async def add_group_custody_checkpoint(
    group_id: uuid.UUID,
    payload: CustodyCheckpointCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationGroupDTO | JSONResponse:
    """Record the same custody stage and reading for every item in a grouped offer."""
    route_key = f"POST:/api/v1/allocation-groups/{group_id}/custody-checkpoints"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    _group, allocations, *_ = await group_for_actor(db, group_id, actor)
    for alloc in sorted(allocations, key=lambda a: a.id):
        await record_custody_checkpoint(db, actor, alloc.id, payload)
    dto = await _fresh_dto(db, group_id, actor, settings)
    await _persist_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        200,
        dto.model_dump(mode="json"),
    )
    return dto


# ---------------------------------------------------------------------------
# Public collector endpoints
# ---------------------------------------------------------------------------


@collector_router.get("/{token}", response_model=CollectorGroupDTO)
async def get_collector_group(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CollectorGroupDTO:
    """Return only the token's own group pickup details. No login is required."""
    rate_limiter.check(
        f"collector:{rate_limit_key(request, token[:8])}", settings.rate_limit_default_per_min
    )
    (
        group,
        allocations,
        donation,
        location,
        donor_profile,
        ngo,
        items_by_id,
    ) = await load_collector_group(db, token)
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
        ) = await load_collector_group(db, token)
    return build_collector_dto(
        group, allocations, donation, location, donor_profile, ngo, items_by_id
    )


@collector_router.post("/{token}/handover-verify", response_model=CollectorGroupDTO)
async def collector_handover_verify(
    token: str,
    payload: CollectorHandoverRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CollectorGroupDTO:
    """Verify the group PIN from a public collector link and record pickup."""
    rate_limiter.check(
        f"collector:{rate_limit_key(request, token[:8])}", settings.rate_limit_default_per_min
    )
    return await collector_verify_handover(db, token, payload, settings=settings)
