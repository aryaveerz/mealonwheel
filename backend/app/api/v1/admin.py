"""Admin verification, unit-separated overview, exceptions, recall freeze, and evidence review."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor, require_roles
from app.models.core import (
    Allocation,
    AllocationGroup,
    AuditLog,
    DistributionReport,
    Donation,
    DonationItem,
    Ngo,
    NgoCapacityWindow,
    NgoDocument,
    OperationalException,
    Profile,
)
from app.models.enums import (
    AllocationStatus,
    DonationStatus,
    EligibilityStatus,
    EvidenceReviewStatus,
    PrimaryRole,
    VerificationStatus,
)
from app.schemas.recipients import AdminVerificationDecisionRequest, NgoProfileDTO
from app.services.events import event_broker
from app.services.ngo_verification import apply_admin_verification_decision, to_ngo_dto
from app.services.verification_requirements import build_verification_scorecard

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class NgoDocumentSummaryDTO(BaseModel):
    id: uuid.UUID
    document_type: str
    extraction_status: str
    extracted_summary: dict[str, Any] | None
    uploaded_at: datetime


class AdminNgoDetailDTO(BaseModel):
    ngo: NgoProfileDTO
    documents: list[NgoDocumentSummaryDTO]
    verification_scorecard: dict[str, Any] | None = None


class SafetyReviewRequest(BaseModel):
    decision: str = Field(..., pattern="^(MATCHABLE|REJECTED_SAFETY)$")
    reason_code: str = Field(..., min_length=2, max_length=64)
    notes: str = Field(..., min_length=3, max_length=1000)


class DisposalRequest(BaseModel):
    method: str = Field(default="DISPOSED", min_length=2, max_length=64)
    reason_code: str = Field(default="SAFETY_DISPOSAL", min_length=2, max_length=64)
    notes: str = Field(..., min_length=3, max_length=1000)


class AuditLogDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_role: str
    action: str
    resource_type: str
    resource_id: uuid.UUID
    reason_code: str | None
    details: dict[str, Any]
    created_at: datetime


class AdminUserDTO(BaseModel):
    id: uuid.UUID
    display_name: str
    email: str | None
    phone: str | None
    primary_role: str
    account_status: str
    ngo_id: uuid.UUID | None
    created_at: datetime


class AdminReportDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    allocation_id: uuid.UUID
    ngo_id: uuid.UUID
    distributed_quantity: int
    unaccounted_quantity: int
    disposition_code: str
    distribution_location: str
    distributed_at: datetime
    review_status: EvidenceReviewStatus
    notes: str | None
    created_at: datetime


class AdminExceptionDTO(BaseModel):
    id: uuid.UUID
    reference_code: str
    severity: str
    category: str
    status: str
    resource_type: str
    resource_id: uuid.UUID
    summary: str
    resolution_notes: str | None
    created_at: datetime


class ExceptionResolveRequest(BaseModel):
    resolution_code: str = Field(..., min_length=2, max_length=64)
    resolution_notes: str = Field(..., min_length=3, max_length=1000)


class RecallFreezeRequest(BaseModel):
    reason_code: str = Field(..., min_length=2, max_length=64)
    notes: str = Field(..., min_length=3, max_length=1000)


class EvidenceReviewRequest(BaseModel):
    decision: EvidenceReviewStatus
    notes: str | None = Field(default=None, max_length=1000)


class UnitFunnelDTO(BaseModel):
    unit_code: str
    offered: int
    allocated: int
    received: int
    distributed_reported: int


class AdminOverviewDTO(BaseModel):
    total_donations: int
    total_allocations: int
    open_exceptions: int
    p0_open_exceptions: int
    pending_verifications: int
    funnels_by_unit: list[UnitFunnelDTO]


@router.get("/ngos", response_model=list[NgoProfileDTO])
async def list_ngos_for_admin(
    status_filter: VerificationStatus | None = Query(default=None, alias="status"),
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[NgoProfileDTO]:
    """List NGOs and Community Fridges for Admin verification review."""
    stmt = select(Ngo)
    if status_filter is not None:
        stmt = stmt.where(Ngo.verification_status == status_filter)
    rows = list((await db.scalars(stmt.order_by(Ngo.created_at.desc()))).all())
    windows = (
        list(
            await db.scalars(
                select(NgoCapacityWindow)
                .where(
                    NgoCapacityWindow.ngo_id.in_([r.id for r in rows]),
                    NgoCapacityWindow.is_active.is_(True),
                )
                .order_by(NgoCapacityWindow.last_availability_updated_at.desc())
            )
        )
        if rows
        else []
    )
    window_by_ngo: dict[uuid.UUID, NgoCapacityWindow] = {}
    for w in windows:
        window_by_ngo.setdefault(w.ngo_id, w)
    return [to_ngo_dto(r, window_by_ngo.get(r.id)) for r in rows]


@router.get("/ngos/{ngo_id}", response_model=AdminNgoDetailDTO)
async def get_ngo_detail_for_admin(
    ngo_id: uuid.UUID,
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AdminNgoDetailDTO:
    """Return full NGO/Community Fridge verification details and document extraction status."""
    ngo = await db.scalar(select(Ngo).where(Ngo.id == ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient organisation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    doc_list = (await db.scalars(select(NgoDocument).where(NgoDocument.ngo_id == ngo_id))).all()
    window = await db.scalar(
        select(NgoCapacityWindow).where(
            NgoCapacityWindow.ngo_id == ngo_id, NgoCapacityWindow.is_active.is_(True)
        )
    )
    return AdminNgoDetailDTO(
        ngo=to_ngo_dto(ngo, window),
        documents=[
            NgoDocumentSummaryDTO(
                id=d.id,
                document_type=d.document_type,
                extraction_status=d.extraction_status,
                extracted_summary=d.extracted_summary,
                uploaded_at=d.uploaded_at,
            )
            for d in doc_list
        ],
        verification_scorecard=build_verification_scorecard(ngo, doc_list),
    )


@router.post("/ngos/{ngo_id}/decision", response_model=NgoProfileDTO)
async def decide_ngo_verification(
    ngo_id: uuid.UUID,
    payload: AdminVerificationDecisionRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileDTO:
    """Approve, reject, suspend, or request more info for an NGO or Community Fridge."""
    return await apply_admin_verification_decision(db, actor, ngo_id, payload)


@router.get("/overview", response_model=AdminOverviewDTO)
async def get_admin_overview(
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AdminOverviewDTO:
    """Return operational counts and strictly unit-separated quantity funnels."""
    donations = (await db.scalars(select(Donation))).all()
    items = (await db.scalars(select(DonationItem))).all()
    allocations = (await db.scalars(select(Allocation))).all()
    exceptions = (await db.scalars(select(OperationalException))).all()
    ngos = (await db.scalars(select(Ngo))).all()
    reports = (await db.scalars(select(DistributionReport))).all()

    offered_by_unit: dict[str, int] = defaultdict(int)
    for item in items:
        offered_by_unit[item.unit_code.value] += item.quantity_offered

    alloc_by_unit: dict[str, int] = defaultdict(int)
    recv_by_unit: dict[str, int] = defaultdict(int)
    alloc_unit_map: dict[uuid.UUID, str] = {}
    for alloc in allocations:
        u = alloc.unit_code.value
        alloc_unit_map[alloc.id] = u
        if alloc.status not in {
            AllocationStatus.REJECTED,
            AllocationStatus.EXPIRED,
            AllocationStatus.CANCELLED,
        }:
            alloc_by_unit[u] += alloc.allocated_quantity
        if alloc.received_quantity is not None:
            recv_by_unit[u] += alloc.received_quantity

    dist_by_unit: dict[str, int] = defaultdict(int)
    for rep in reports:
        u = alloc_unit_map.get(rep.allocation_id, "SERVINGS")
        dist_by_unit[u] += rep.distributed_quantity

    all_units = sorted(
        set(offered_by_unit) | set(alloc_by_unit) | set(recv_by_unit) | set(dist_by_unit)
    )
    funnels = [
        UnitFunnelDTO(
            unit_code=u,
            offered=offered_by_unit[u],
            allocated=alloc_by_unit[u],
            received=recv_by_unit[u],
            distributed_reported=dist_by_unit[u],
        )
        for u in all_units
    ]

    open_ex = [e for e in exceptions if e.status == "OPEN"]
    p0_ex = [e for e in open_ex if e.severity == "P0"]
    pending_ngos = [
        n
        for n in ngos
        if n.verification_status in {VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW}
    ]

    return AdminOverviewDTO(
        total_donations=len(donations),
        total_allocations=len(allocations),
        open_exceptions=len(open_ex),
        p0_open_exceptions=len(p0_ex),
        pending_verifications=len(pending_ngos),
        funnels_by_unit=funnels,
    )


@router.get("/exceptions", response_model=list[AdminExceptionDTO])
async def list_exceptions(
    status_filter: str | None = Query(default=None, alias="status"),
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AdminExceptionDTO]:
    """List operational exceptions ordered newest first."""
    stmt = select(OperationalException)
    if status_filter is not None:
        stmt = stmt.where(OperationalException.status == status_filter)
    rows = (await db.scalars(stmt.order_by(OperationalException.created_at.desc()))).all()
    return [
        AdminExceptionDTO(
            id=e.id,
            reference_code=e.reference_code,
            severity=e.severity,
            category=e.category,
            status=e.status,
            resource_type=e.resource_type,
            resource_id=e.resource_id,
            summary=e.summary,
            resolution_notes=e.resolution_notes,
            created_at=e.created_at,
        )
        for e in rows
    ]


@router.post("/exceptions/{exception_id}/resolve", response_model=AdminExceptionDTO)
async def resolve_exception(
    exception_id: uuid.UUID,
    payload: ExceptionResolveRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> AdminExceptionDTO:
    """Resolve an operational exception with mandatory resolution code and audit log."""
    exc = await db.scalar(
        select(OperationalException).where(OperationalException.id == exception_id)
    )
    if exc is None:
        raise AppError(
            code="EXCEPTION_NOT_FOUND",
            message="Operational exception not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    exc.status = "RESOLVED"
    exc.resolution_notes = payload.resolution_notes
    exc.resolved_by = actor.user_id
    exc.resolved_at = datetime.now(UTC)

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="EXCEPTION_RESOLVED",
            resource_type="OPERATIONAL_EXCEPTION",
            resource_id=exc.id,
            reason_code=payload.resolution_code,
            details={"notes": payload.resolution_notes},
        )
    )
    await db.commit()
    await db.refresh(exc)
    await event_broker.publish("exception_resolved", {"exception_id": str(exc.id)})
    return AdminExceptionDTO(
        id=exc.id,
        reference_code=exc.reference_code,
        severity=exc.severity,
        category=exc.category,
        status=exc.status,
        resource_type=exc.resource_type,
        resource_id=exc.resource_id,
        summary=exc.summary,
        resolution_notes=exc.resolution_notes,
        created_at=exc.created_at,
    )


@router.post("/donations/{donation_id}/recall")
async def recall_quarantine_donation(
    donation_id: uuid.UUID,
    payload: RecallFreezeRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Quarantine-freeze a donation and all active child allocations on safety recall."""
    donation = await db.scalar(select(Donation).where(Donation.id == donation_id))
    if donation is None:
        raise AppError(
            code="DONATION_NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    donation.status = DonationStatus.REJECTED_SAFETY
    allocs = (
        await db.scalars(select(Allocation).where(Allocation.donation_id == donation_id))
    ).all()
    frozen_count = 0
    for alloc in allocs:
        if alloc.status not in {
            AllocationStatus.DISPOSED,
            AllocationStatus.CANCELLED,
            AllocationStatus.EXPIRED,
            AllocationStatus.REJECTED,
        }:
            alloc.status = AllocationStatus.QUARANTINED
            frozen_count += 1

    db.add(
        OperationalException(
            reference_code=f"EXC-RECALL-{uuid.uuid4().hex[:6].upper()}",
            severity="P0",
            category="SAFETY_RECALL",
            status="OPEN",
            resource_type="DONATION",
            resource_id=donation.id,
            summary=f"Recall freeze triggered: {payload.notes}",
        )
    )
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DONATION_RECALL_FREEZE",
            resource_type="DONATION",
            resource_id=donation.id,
            reason_code=payload.reason_code,
            details={"frozen_allocations": frozen_count, "notes": payload.notes},
        )
    )
    await db.commit()
    await event_broker.publish(
        "donation_recalled",
        {"donation_id": str(donation.id), "frozen_allocations": frozen_count},
    )
    return {
        "donation_id": str(donation.id),
        "status": donation.status.value,
        "frozen_allocations": frozen_count,
    }


@router.post("/reports/{report_id}/review")
async def review_distribution_report(
    report_id: uuid.UUID,
    payload: EvidenceReviewRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Apply Admin human review status to an NGO/Fridge distribution report."""
    rep = await db.scalar(select(DistributionReport).where(DistributionReport.id == report_id))
    if rep is None:
        raise AppError(
            code="REPORT_NOT_FOUND",
            message="Distribution report not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    rep.review_status = payload.decision
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DISTRIBUTION_REPORT_REVIEWED",
            resource_type="DISTRIBUTION_REPORT",
            resource_id=rep.id,
            reason_code=payload.decision.value,
            details={"notes": payload.notes},
        )
    )
    await db.commit()
    return {"report_id": str(rep.id), "review_status": rep.review_status.value}


@router.post("/donations/{donation_id}/safety-review")
async def admin_safety_review(
    donation_id: uuid.UUID,
    payload: SafetyReviewRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Human Admin review for donations parked in ELIGIBILITY_REVIEW."""
    donation = await db.scalar(select(Donation).where(Donation.id == donation_id).with_for_update())
    if donation is None:
        raise AppError(
            code="DONATION_NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if donation.status != DonationStatus.ELIGIBILITY_REVIEW:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Donation is not awaiting a safety review.",
            status_code=status.HTTP_409_CONFLICT,
            details={"status": donation.status.value},
        )
    items = list(
        await db.scalars(
            select(DonationItem)
            .where(DonationItem.donation_id == donation.id)
            .order_by(DonationItem.id.asc())
            .with_for_update()
        )
    )
    prev_status = donation.status
    if payload.decision == "MATCHABLE":
        donation.status = DonationStatus.MATCHABLE
        for item in items:
            if item.eligibility_status == EligibilityStatus.NEEDS_HUMAN_REVIEW:
                item.eligibility_status = EligibilityStatus.ELIGIBLE_FOR_MATCHING
        action = "SAFETY_REVIEW_APPROVED"
    else:
        donation.status = DonationStatus.REJECTED_SAFETY
        for item in items:
            item.eligibility_status = EligibilityStatus.INELIGIBLE
        action = "SAFETY_REVIEW_REJECTED"

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action=action,
            resource_type="DONATION",
            resource_id=donation.id,
            reason_code=payload.reason_code,
            details={
                "previous_status": prev_status.value,
                "decision": payload.decision,
                "notes": payload.notes,
            },
        )
    )
    await db.commit()
    await event_broker.publish(
        "safety_review_recorded",
        {"donation_id": str(donation.id), "decision": payload.decision},
    )
    return {
        "donation_id": str(donation.id),
        "status": donation.status.value,
        "decision": payload.decision,
    }


@router.post("/allocations/{group_or_allocation_id}/disposal")
async def admin_verify_disposal(
    group_or_allocation_id: uuid.UUID,
    payload: DisposalRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Admin verifies safe disposal of a quarantined or spoiled offer."""
    group = await db.scalar(
        select(AllocationGroup)
        .where(AllocationGroup.id == group_or_allocation_id)
        .with_for_update()
    )
    if group is None:
        alloc = await db.scalar(select(Allocation).where(Allocation.id == group_or_allocation_id))
        if alloc is None or alloc.group_id is None:
            raise AppError(
                code="NOT_FOUND",
                message="Allocation offer not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        group = await db.scalar(
            select(AllocationGroup).where(AllocationGroup.id == alloc.group_id).with_for_update()
        )
        if group is None:
            raise AppError(
                code="NOT_FOUND",
                message="Allocation offer not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    allocations = list(
        await db.scalars(
            select(Allocation)
            .where(Allocation.group_id == group.id)
            .order_by(Allocation.id.asc())
            .with_for_update()
        )
    )
    allowed = {AllocationStatus.SPOILED_IN_TRANSIT, AllocationStatus.QUARANTINED}
    if not allocations or any(a.status not in allowed for a in allocations):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Only quarantined or spoiled offers can be marked disposed.",
            status_code=status.HTTP_409_CONFLICT,
        )
    for alloc in allocations:
        alloc.status = AllocationStatus.DISPOSED
        alloc.rejection_reason = payload.method

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_DISPOSAL_VERIFIED",
            resource_type="ALLOCATION_GROUP",
            resource_id=group.id,
            reason_code=payload.reason_code,
            details={
                "method": payload.method,
                "notes": payload.notes,
                "allocation_ids": [str(a.id) for a in allocations],
            },
        )
    )
    await db.commit()
    await event_broker.publish(
        "allocation_disposed", {"group_id": str(group.id), "method": payload.method}
    )
    return {
        "group_id": str(group.id),
        "status": AllocationStatus.DISPOSED.value,
        "allocation_count": len(allocations),
    }


@router.get("/audit-logs")
async def list_audit_logs(
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    resource_id: uuid.UUID | None = Query(default=None),
    actor_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List audit log rows for Admin investigation, newest first."""
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if resource_id is not None:
        stmt = stmt.where(AuditLog.resource_id == resource_id)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    rows = list(
        await db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit))
    )
    return {
        "items": [AuditLogDTO.model_validate(r).model_dump(mode="json") for r in rows],
        "count": len(rows),
        "limit": limit,
        "offset": offset,
    }


@router.get("/reports", response_model=list[AdminReportDTO])
async def list_reports(
    review_status: EvidenceReviewStatus | None = Query(default=None),
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AdminReportDTO]:
    """List distribution reports awaiting or completing evidence review."""
    stmt = select(DistributionReport)
    if review_status is not None:
        stmt = stmt.where(DistributionReport.review_status == review_status)
    rows = list(await db.scalars(stmt.order_by(DistributionReport.created_at.desc())))
    return [AdminReportDTO.model_validate(r) for r in rows]


@router.post("/allocations/{allocation_id}/evidence-review")
async def review_report_by_allocation(
    allocation_id: uuid.UUID,
    payload: EvidenceReviewRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Review evidence by allocation id (maps to that allocation's report)."""
    rep = await db.scalar(
        select(DistributionReport).where(DistributionReport.allocation_id == allocation_id)
    )
    if rep is None:
        raise AppError(
            code="REPORT_NOT_FOUND",
            message="Distribution report not found for this allocation.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    rep.review_status = payload.decision
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DISTRIBUTION_REPORT_REVIEWED",
            resource_type="DISTRIBUTION_REPORT",
            resource_id=rep.id,
            reason_code=payload.decision.value,
            details={"notes": payload.notes},
        )
    )
    await db.commit()
    return {"report_id": str(rep.id), "review_status": rep.review_status.value}


@router.get("/users", response_model=list[AdminUserDTO])
async def list_users(
    _actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list[AdminUserDTO]:
    """List platform users for Admin operations. Contact fields are visible to Admin only."""
    from app.models.core import NgoMembership

    profiles = list(await db.scalars(select(Profile).order_by(Profile.created_at.desc())))
    member_rows = (await db.scalars(select(NgoMembership))).all()
    ngo_by_user = {m.user_id: m.ngo_id for m in member_rows}
    return [
        AdminUserDTO(
            id=p.id,
            display_name=p.display_name,
            email=p.email,
            phone=p.phone,
            primary_role=p.primary_role.value,
            account_status=p.account_status.value,
            ngo_id=ngo_by_user.get(p.id),
            created_at=p.created_at,
        )
        for p in profiles
    ]
