"""Recipient (NGO_SHELTER & COMMUNITY_FRIDGE) profile, documents, and capacity endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor, get_onboarding_actor, require_roles
from app.models.core import (
    Allocation,
    AllocationGroup,
    DistributionReport,
    Donation,
    DonationItem,
    Location,
    Ngo,
    NgoCapacityWindow,
    NgoDocument,
    Profile,
)
from app.models.enums import AllocationStatus, PrimaryRole, RecipientType
from app.schemas.donations import AllocationGroupDTO
from app.schemas.recipients import (
    LiveCapacityUpdateRequest,
    NgoApplicationRequest,
    NgoCapacityResponse,
    NgoDocumentRegisterRequest,
    NgoProfileDTO,
)
from app.services.groups import build_group_dto
from app.services.ngo_verification import (
    submit_ngo_application,
    to_ngo_dto,
    update_live_capacity,
)
from app.services.verification_requirements import (
    build_verification_scorecard,
    document_type_codes,
    requirements_for,
    serialize_requirements,
)

router = APIRouter(prefix="/api/v1/ngos", tags=["recipients"])


@router.get("/me", response_model=NgoProfileDTO)
async def get_my_ngo(
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileDTO:
    """Return the caller's NGO or Community Fridge profile."""
    if actor.ngo_id is None:
        raise AppError(
            code="NGO_NOT_LINKED",
            message="No NGO or Community Fridge linked to this user.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == actor.ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient profile not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    window = await _active_window_for_ngo(db, ngo.id)
    return to_ngo_dto(ngo, window)


async def _active_window_for_ngo(db: AsyncSession, ngo_id: uuid.UUID) -> NgoCapacityWindow | None:
    return await db.scalar(
        select(NgoCapacityWindow)
        .where(NgoCapacityWindow.ngo_id == ngo_id, NgoCapacityWindow.is_active.is_(True))
        .order_by(NgoCapacityWindow.last_availability_updated_at.desc())
    )


@router.get("/document-requirements")
async def get_document_requirements(
    recipient_type: RecipientType = Query(default=RecipientType.NGO_SHELTER),
) -> dict[str, Any]:
    """Return the required verification documents and benchmark rubric for a recipient type."""
    return serialize_requirements(recipient_type)


@router.get("/me/verification")
async def get_my_verification(
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return the caller's checklist, uploaded documents, and advisory benchmark scorecard."""
    if actor.ngo_id is None:
        raise AppError(
            code="NGO_NOT_LINKED",
            message="No NGO or Community Fridge linked to this user.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == actor.ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient profile not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    docs = (await db.scalars(select(NgoDocument).where(NgoDocument.ngo_id == ngo.id))).all()
    return {
        "ngo_id": str(ngo.id),
        "verification_status": ngo.verification_status.value,
        "requirements": serialize_requirements(ngo.recipient_type),
        "scorecard": build_verification_scorecard(ngo, docs),
        "uploaded_documents": [
            {
                "id": str(d.id),
                "document_type": d.document_type,
                "mime_type": d.mime_type,
                "size_bytes": d.size_bytes,
                "extraction_status": d.extraction_status,
                "uploaded_at": d.uploaded_at.isoformat(),
            }
            for d in docs
        ],
    }


@router.post("/applications", response_model=NgoProfileDTO, status_code=status.HTTP_201_CREATED)
async def create_or_update_application(
    payload: NgoApplicationRequest,
    actor: AuthenticatedActor = Depends(get_onboarding_actor),
    db: AsyncSession = Depends(get_db),
) -> NgoProfileDTO:
    """Submit or save an NGO_SHELTER or COMMUNITY_FRIDGE verification application."""
    if actor.primary_role != PrimaryRole.NGO_MEMBER:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to perform this action.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return await submit_ngo_application(db, actor, payload)


@router.post("/{ngo_id}/documents", status_code=status.HTTP_201_CREATED)
async def register_ngo_document(
    ngo_id: uuid.UUID,
    payload: NgoDocumentRegisterRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Attach a signed-URL uploaded verification document to an NGO or Community Fridge."""
    if actor.ngo_id != ngo_id:
        raise AppError(
            code="FORBIDDEN",
            message="You can only attach documents to your own organisation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == ngo_id))
    if ngo is None:
        raise AppError(
            code="NGO_NOT_FOUND",
            message="Recipient profile not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    allowed_types = document_type_codes(ngo.recipient_type)
    doc_type = payload.document_type.strip().upper()
    if doc_type not in allowed_types:
        raise AppError(
            code="UNSUPPORTED_DOCUMENT_TYPE",
            message="Document type is not part of the verification checklist.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details={
                "document_type": doc_type,
                "allowed": sorted(allowed_types),
            },
        )
    reqs = {r.code: r for r in requirements_for(ngo.recipient_type)}
    req = reqs[doc_type]
    if payload.mime_type not in req.accepted_mime_types:
        raise AppError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="Only PDF, JPEG, PNG, and WEBP uploads are permitted.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if payload.size_bytes > req.max_size_mb * 1024 * 1024:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File exceeds {req.max_size_mb} MB limit.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if not payload.storage_path.startswith(f"{actor.user_id}/"):
        raise AppError(
            code="INVALID_OBJECT_PATH",
            message="Storage path must belong to the uploading user.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    doc = NgoDocument(
        ngo_id=ngo_id,
        document_type=doc_type,
        storage_path=payload.storage_path,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        uploaded_by=actor.user_id,
        extraction_status="PENDING",
    )
    db.add(doc)
    await db.commit()
    return {"id": str(doc.id), "extraction_status": doc.extraction_status}


@router.get("/me/capacity", response_model=NgoCapacityResponse)
async def get_my_capacity(
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
) -> NgoCapacityResponse:
    """Fetch the active live capacity window for the caller's NGO or Community Fridge."""
    if actor.ngo_id is None:
        raise AppError(
            code="NGO_NOT_LINKED",
            message="No NGO or Community Fridge linked to this user.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    window = await db.scalar(
        select(NgoCapacityWindow).where(
            NgoCapacityWindow.ngo_id == actor.ngo_id,
            NgoCapacityWindow.is_active.is_(True),
        )
    )
    if window is None:
        raise AppError(
            code="CAPACITY_NOT_CONFIGURED",
            message="No active capacity window found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return NgoCapacityResponse(
        ngo_id=window.ngo_id,
        unit_code=window.unit_code,
        current_demand=window.current_demand,
        total_capacity=window.total_capacity,
        remaining_capacity=window.remaining_capacity,
        minimum_quantity=window.minimum_quantity,
        partial_acceptance_allowed=window.partial_acceptance_allowed,
        window_start=window.window_start,
        window_end=window.window_end,
        last_availability_updated_at=window.last_availability_updated_at,
    )


@router.put("/me/capacity", response_model=NgoCapacityResponse)
async def put_my_capacity(
    payload: LiveCapacityUpdateRequest,
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
) -> NgoCapacityResponse:
    """Update live demand, available intake capacity, and freshness timestamp."""
    return await update_live_capacity(db, actor, payload)


@router.get("/me/allocations", response_model=list[AllocationGroupDTO])
async def list_my_allocations(
    status_filter: AllocationStatus | None = Query(default=None, alias="status"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.NGO_MEMBER)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[AllocationGroupDTO]:
    """List grouped offers addressed to the caller's NGO with stage-gated contact details."""
    if actor.ngo_id is None:
        raise AppError(
            code="NGO_NOT_LINKED",
            message="No NGO or Community Fridge linked to this user.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    groups = list(
        await db.scalars(
            select(AllocationGroup)
            .where(AllocationGroup.ngo_id == actor.ngo_id)
            .order_by(AllocationGroup.created_at.desc())
        )
    )
    if not groups:
        return []
    group_ids = [g.id for g in groups]
    allocations = list(
        await db.scalars(
            select(Allocation)
            .options(selectinload(Allocation.custody_checkpoints))
            .where(Allocation.group_id.in_(group_ids))
            .order_by(Allocation.id.asc())
        )
    )
    from app.services.allocation import enforce_lazy_expiry

    expired_any = False
    for alloc in allocations:
        if await enforce_lazy_expiry(db, alloc):
            expired_any = True
    if expired_any:
        await db.commit()
        allocations = list(
            await db.scalars(
                select(Allocation)
                .options(selectinload(Allocation.custody_checkpoints))
                .where(Allocation.group_id.in_(group_ids))
                .order_by(Allocation.id.asc())
            )
        )
    allocs_by_group: dict[uuid.UUID, list[Allocation]] = {}
    for alloc in allocations:
        if alloc.group_id is not None:
            allocs_by_group.setdefault(alloc.group_id, []).append(alloc)

    donation_ids = sorted({g.donation_id for g in groups})
    donations_list = list(await db.scalars(select(Donation).where(Donation.id.in_(donation_ids))))
    donations_by_id = {d.id: d for d in donations_list}
    loc_ids = sorted({d.location_id for d in donations_list})
    location_rows = (
        list(await db.scalars(select(Location).where(Location.id.in_(loc_ids)))) if loc_ids else []
    )
    locations_by_id = {loc.id: loc for loc in location_rows}
    donor_ids = sorted({d.donor_user_id for d in donations_list})
    profiles_by_id = (
        {p.id: p for p in await db.scalars(select(Profile).where(Profile.id.in_(donor_ids)))}
        if donor_ids
        else {}
    )
    ngos = (await db.scalars(select(Ngo).where(Ngo.id == actor.ngo_id))).all()
    ngo = ngos[0] if ngos else None
    all_allocs = sorted(allocations, key=lambda a: a.id)
    item_ids = sorted({a.donation_item_id for a in all_allocs})
    items_by_id = (
        {
            i.id: i
            for i in await db.scalars(select(DonationItem).where(DonationItem.id.in_(item_ids)))
        }
        if item_ids
        else {}
    )
    alloc_ids = [a.id for a in all_allocs]
    reports_by_alloc = (
        {
            r.allocation_id: r
            for r in await db.scalars(
                select(DistributionReport).where(DistributionReport.allocation_id.in_(alloc_ids))
            )
        }
        if alloc_ids
        else {}
    )

    result: list[AllocationGroupDTO] = []
    for group in groups:
        group_allocs = allocs_by_group.get(group.id, [])
        if status_filter is not None and not any(a.status == status_filter for a in group_allocs):
            continue
        donation = donations_by_id.get(group.donation_id)
        dto = build_group_dto(
            group,
            group_allocs,
            donation=donation,
            location=(locations_by_id.get(donation.location_id) if donation is not None else None),
            donor_profile=(
                profiles_by_id.get(donation.donor_user_id) if donation is not None else None
            ),
            ngo=ngo,
            items_by_id=items_by_id,
            reports_by_alloc=reports_by_alloc,
            settings=settings,
            include_secrets=False,
        )
        result.append(dto)
    return result
