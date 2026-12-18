"""Allocation lifecycle, handover verification, 5-stage custody, and distribution endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.security import AuthenticatedActor, require_roles
from app.models.core import Allocation, AuditLog, Donation, OperationalException
from app.models.enums import AllocationStatus, PrimaryRole
from app.schemas.donations import (
    AllocationAcceptRequest,
    AllocationConfirmedDetailDTO,
    AllocationOfferSummaryDTO,
    AllocationRejectRequest,
    AmendmentConfirmRequest,
    AmendmentRequest,
    CustodyCheckpointCreateRequest,
    CustodyCheckpointDTO,
    DistributionReportCreateRequest,
    DistributionReportDTO,
    HandoverVerifyRequest,
)
from app.services.allocation import (
    accept_allocation,
    cancel_allocation,
    confirm_amendment,
    enforce_lazy_expiry,
    get_allocation_with_context,
    propose_amendment,
    reject_allocation,
    to_stage_gated_dto,
)
from app.services.custody import (
    record_custody_checkpoint,
    submit_distribution_report,
    verify_handover_pin,
)

router = APIRouter(prefix="/api/v1/allocations", tags=["allocations"])

_SPOILAGE_BLOCKED_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.REJECTED,
        AllocationStatus.CANCELLED,
        AllocationStatus.EXPIRED,
        AllocationStatus.DISPOSED,
        AllocationStatus.DISTRIBUTED_REPORTED,
    }
)


class SpoilageReportRequest(BaseModel):
    """Payload to mark an active allocation as spoiled in transit or storage."""

    reason_code: str = Field(default="COLD_CHAIN_SPOILAGE", min_length=2, max_length=120)
    note: str | None = Field(default=None, max_length=500)


async def _assert_allocation_viewer(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation: Allocation,
) -> None:
    if actor.primary_role == PrimaryRole.ADMIN:
        return
    if actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id == allocation.ngo_id:
        return
    if actor.primary_role == PrimaryRole.DONOR:
        donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
        if donation is not None and donation.donor_user_id == actor.user_id:
            return
    raise AppError(
        code="FORBIDDEN",
        message="You do not have permission to view this allocation.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


async def _persist_idempotency_if_present(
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
        db,
        actor_id,
        route_key,
        idempotency_key,
        payload_dict,
        response_status,
        response_body,
    )
    await db.commit()


@router.get(
    "/{allocation_id}",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def get_allocation(
    allocation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO:
    """Return stage-gated allocation details after enforcing ownership and lazy expiry."""
    allocation, item, location, donor_profile = await get_allocation_with_context(db, allocation_id)
    await _assert_allocation_viewer(db, actor, allocation)

    if await enforce_lazy_expiry(db, allocation):
        await db.commit()
        await db.refresh(allocation)

    return to_stage_gated_dto(
        allocation,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )


@router.post(
    "/{allocation_id}/accept",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def accept_offer(
    allocation_id: uuid.UUID,
    payload: AllocationAcceptRequest = Body(default_factory=AllocationAcceptRequest),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Accept an OFFERED allocation, enforcing lazy expiry and assigning pickup_owner_id."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/accept"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await accept_allocation(
        db, actor, allocation_id, pickup_owner_id=payload.pickup_owner_id
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/reject",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def reject_offer(
    allocation_id: uuid.UUID,
    payload: AllocationRejectRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Reject an offered allocation and release reserved quantities transactionally."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/reject"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await reject_allocation(
        db, actor, allocation_id, reason_code=payload.reason_code
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/cancel",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def cancel_offer(
    allocation_id: uuid.UUID,
    payload: AllocationRejectRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Cancel a pre-pickup allocation and release reserved quantities back to the pool."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/cancel"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json") if payload is not None else {}
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await cancel_allocation(
        db,
        actor,
        allocation_id,
        reason_code=payload.reason_code if payload is not None else None,
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/amendment-propose",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def propose_allocation_amendment(
    allocation_id: uuid.UUID,
    payload: AmendmentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Propose a smaller partial-acceptance quantity for an OFFERED allocation."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/amendment-propose"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await propose_amendment(
        db,
        actor,
        allocation_id,
        amended_quantity=payload.amended_quantity,
        reason=payload.reason,
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/amendment-confirm",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def confirm_allocation_amendment(
    allocation_id: uuid.UUID,
    payload: AmendmentConfirmRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Confirm or decline an NGO partial-quantity amendment as the donor or Admin."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/amendment-confirm"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await confirm_amendment(
        db,
        actor,
        allocation_id,
        approve=payload.approve,
        note=payload.note,
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/handover-verify",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def verify_handover(
    allocation_id: uuid.UUID,
    payload: HandoverVerifyRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Verify the 6-digit handover PIN and record the PICKUP custody checkpoint."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/handover-verify"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation, _checkpoint = await verify_handover_pin(
        db, actor, allocation_id, payload, settings=settings
    )
    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/custody-checkpoints",
    response_model=CustodyCheckpointDTO,
    status_code=status.HTTP_201_CREATED,
)
async def add_custody_checkpoint(
    allocation_id: uuid.UUID,
    payload: CustodyCheckpointCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> CustodyCheckpointDTO | JSONResponse:
    """Record a 5-stage chain-of-custody checkpoint and enforce FSSAI thermal safety rules."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/custody-checkpoints"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    checkpoint = await record_custody_checkpoint(db, actor, allocation_id, payload)
    dto = CustodyCheckpointDTO.model_validate(checkpoint)
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_201_CREATED,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/distribution-report",
    response_model=DistributionReportDTO,
    status_code=status.HTTP_201_CREATED,
)
async def create_distribution_report(
    allocation_id: uuid.UUID,
    payload: DistributionReportCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> DistributionReportDTO | JSONResponse:
    """Submit a final distribution or verified disposal report for an allocation."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/distribution-report"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    report = await submit_distribution_report(db, actor, allocation_id, payload)
    dto = DistributionReportDTO.model_validate(report)
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_201_CREATED,
        dto.model_dump(mode="json"),
    )
    return dto


@router.post(
    "/{allocation_id}/spoilage",
    response_model=AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO,
)
async def report_spoilage(
    allocation_id: uuid.UUID,
    payload: SpoilageReportRequest = Body(default_factory=SpoilageReportRequest),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AllocationConfirmedDetailDTO | AllocationOfferSummaryDTO | JSONResponse:
    """Mark an allocation as SPOILED_IN_TRANSIT and open a P0 operational exception."""
    route_key = f"POST:/api/v1/allocations/{allocation_id}/spoilage"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        return JSONResponse(status_code=cached[0], content=cached[1])

    allocation = await db.scalar(
        select(Allocation).where(Allocation.id == allocation_id).with_for_update()
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    await _assert_allocation_viewer(db, actor, allocation)

    if allocation.status in _SPOILAGE_BLOCKED_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Cannot report spoilage for an allocation in its current terminal state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    allocation.status = AllocationStatus.SPOILED_IN_TRANSIT
    allocation.rejection_reason = payload.reason_code[:120]

    db.add(
        OperationalException(
            reference_code=f"EXC-{uuid.uuid4().hex[:10].upper()}",
            severity="P0",
            category="COLD_CHAIN_SPOILAGE",
            status="OPEN",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            summary=(
                f"Spoilage reported ({payload.reason_code})"
                + (f": {payload.note}" if payload.note else ".")
            ),
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_MARKED_SPOILED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            reason_code=payload.reason_code,
            details={"note": payload.note},
        )
    )
    await db.commit()

    loaded, item, location, donor_profile = await get_allocation_with_context(db, allocation.id)
    dto = to_stage_gated_dto(
        loaded,
        item=item,
        location=location,
        donor_profile=donor_profile,
    )
    await _persist_idempotency_if_present(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    return dto
