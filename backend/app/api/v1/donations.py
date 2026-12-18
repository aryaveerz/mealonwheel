"""Surplus food donation intake, deterministic matching, and split allocation endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.security import AuthenticatedActor, require_roles
from app.integrations.geo import RouteMatrixService
from app.models.core import (
    Allocation,
    AuditLog,
    Donation,
    DonationItem,
    Location,
    Ngo,
    NgoCapacityWindow,
    OperationalException,
    Profile,
)
from app.models.enums import (
    AllocationStatus,
    DonationStatus,
    EligibilityStatus,
    PrimaryRole,
)
from app.schemas.donations import (
    AllocationConfirmedDetailDTO,
    AllocationCreateRequest,
    AllocationOfferSummaryDTO,
    DonationCancelRequest,
    DonationCreateRequest,
    DonationDTO,
    MatchingCandidateDTO,
    MatchingRequest,
    MatchingResponse,
    PickupLocationDTO,
    SuggestedSplitDTO,
)
from app.services.allocation import (
    create_allocations,
    enforce_lazy_expiry,
    to_stage_gated_dto,
)
from app.services.eligibility import derive_donation_status, evaluate_item_eligibility
from app.services.groups import list_group_dtos_for_donation
from app.services.matching import (
    CandidateRecord,
    SplitCandidateInput,
    evaluate_candidates_for_item,
    suggest_item_splits,
)

router = APIRouter(prefix="/api/v1/donations", tags=["donations"])

_CANCELLABLE_DONATION_STATUSES: frozenset[DonationStatus] = frozenset(
    {
        DonationStatus.SUBMITTED,
        DonationStatus.ELIGIBILITY_REVIEW,
        DonationStatus.MATCHABLE,
        DonationStatus.OFFER_SENT,
        DonationStatus.ALLOCATED,
    }
)
_CANCELLABLE_ALLOCATION_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.OFFERED,
        AllocationStatus.ACCEPTED,
        AllocationStatus.AMENDMENT_REQUESTED,
        AllocationStatus.AMENDMENT_PENDING,
    }
)


def _pickup_location_dto(location: Location | None) -> PickupLocationDTO | None:
    if location is None:
        return None
    return PickupLocationDTO(
        id=location.id,
        label=location.label,
        address_line_1=location.address_line_1,
        locality=location.locality,
        city=location.city,
        state=location.state,
        postal_code=location.postal_code,
        latitude=location.latitude,
        longitude=location.longitude,
    )


async def _enrich_donation_dto(
    db: AsyncSession,
    donation: Donation,
    actor: AuthenticatedActor,
    settings: Settings,
) -> DonationDTO:
    """Attach pickup location, donor name, and stage-gated allocation groups."""
    location = await db.scalar(select(Location).where(Location.id == donation.location_id))
    donor_profile = await db.scalar(select(Profile).where(Profile.id == donation.donor_user_id))
    include_secrets = actor.primary_role in {PrimaryRole.DONOR, PrimaryRole.ADMIN}
    viewer_ngo_id = actor.ngo_id if actor.primary_role == PrimaryRole.NGO_MEMBER else None
    groups = await list_group_dtos_for_donation(
        db,
        donation,
        settings=settings,
        include_secrets=include_secrets,
        viewer_ngo_id=viewer_ngo_id,
    )
    dto = DonationDTO.model_validate(donation)
    dto.pickup_location = _pickup_location_dto(location)
    dto.donor_display_name = donor_profile.display_name if donor_profile is not None else None
    dto.allocation_groups = groups
    return dto


@router.get("", response_model=list[DonationDTO])
async def list_donations(
    mine: bool = Query(default=False),
    status_filter: DonationStatus | None = Query(default=None, alias="status"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[DonationDTO]:
    """List surplus donations owned by the current donor (or all donations for Admin)."""
    stmt = select(Donation).options(selectinload(Donation.items))
    if actor.primary_role != PrimaryRole.ADMIN or mine:
        stmt = stmt.where(Donation.donor_user_id == actor.user_id)
    if status_filter is not None:
        stmt = stmt.where(Donation.status == status_filter)
    rows = (await db.scalars(stmt.order_by(Donation.created_at.desc()))).all()
    result: list[DonationDTO] = []
    for row in rows:
        result.append(await _enrich_donation_dto(db, row, actor, settings))
    return result


@router.post("", response_model=DonationDTO, status_code=status.HTTP_201_CREATED)
async def create_donation(
    payload: DonationCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DonationDTO | JSONResponse:
    """Create a surplus food donation and evaluate deterministic FSSAI/IFSA eligibility."""
    route_key = "POST:/api/v1/donations"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        cached_status, cached_body = cached
        return JSONResponse(status_code=cached_status, content=cached_body)

    location = await db.scalar(select(Location).where(Location.id == payload.location_id))
    if location is None:
        raise AppError(
            code="NOT_FOUND",
            message="Pickup location not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if actor.primary_role != PrimaryRole.ADMIN and location.owner_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to use this pickup location.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    now = datetime.now(UTC)
    donation = Donation(
        id=uuid.uuid4(),
        reference_code=f"MOW-{uuid.uuid4().hex[:8].upper()}",
        donor_user_id=actor.user_id,
        location_id=payload.location_id,
        status=DonationStatus.SUBMITTED,
        pickup_responsibility=payload.pickup_responsibility,
        donor_safety_confirmed=payload.donor_safety_confirmed,
        good_samaritan_ack=payload.good_samaritan_ack,
        pickup_ready_from=payload.pickup_ready_from,
        pickup_deadline_at=payload.pickup_deadline_at,
        notes=payload.notes,
    )

    created_items: list[DonationItem] = []
    for item_req in payload.items:
        eligibility = evaluate_item_eligibility(
            thermal_regime=item_req.thermal_regime,
            temp_at_submission_c=item_req.temp_at_submission_c,
            contamination_status=item_req.contamination_status,
            prepared_at=item_req.prepared_at,
            last_suitable_consumption_time=item_req.last_suitable_consumption_time,
            is_pre_packed=item_req.is_pre_packed,
            fssai_license_no=item_req.fssai_license_no,
            batch_lot_no=item_req.batch_lot_no,
            food_category=item_req.food_category,
            now=now,
        )
        created_items.append(
            DonationItem(
                id=uuid.uuid4(),
                donation_id=donation.id,
                name=item_req.name,
                food_category=item_req.food_category,
                dietary_type=item_req.dietary_type,
                allergen_tags=item_req.allergen_tags,
                is_pre_packed=item_req.is_pre_packed,
                fssai_license_no=item_req.fssai_license_no,
                batch_lot_no=item_req.batch_lot_no,
                unit_code=item_req.unit_code,
                quantity_offered=item_req.quantity_offered,
                remaining_quantity=item_req.quantity_offered,
                thermal_regime=item_req.thermal_regime,
                temp_at_submission_c=item_req.temp_at_submission_c,
                contamination_status=item_req.contamination_status,
                eligibility_status=eligibility.status,
                prepared_at=item_req.prepared_at,
                last_suitable_consumption_time=item_req.last_suitable_consumption_time,
            )
        )

    donation.status = derive_donation_status(created_items)
    db.add(donation)
    db.add_all(created_items)
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DONATION_CREATED",
            resource_type="DONATION",
            resource_id=donation.id,
            details={
                "reference_code": donation.reference_code,
                "status": donation.status.value,
                "item_count": len(created_items),
            },
        )
    )

    await db.flush()
    await db.refresh(donation, attribute_names=["items"])
    dto = await _enrich_donation_dto(db, donation, actor, settings)
    dto.pickup_location = _pickup_location_dto(location)
    dto.donor_display_name = actor.display_name

    await store_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_201_CREATED,
        dto.model_dump(mode="json"),
    )
    await db.commit()
    return dto


@router.get("/{donation_id}", response_model=DonationDTO)
async def get_donation(
    donation_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DonationDTO:
    """Return a donation and its items if the actor is the donor, matched NGO, or Admin."""
    donation = await db.scalar(
        select(Donation)
        .options(
            selectinload(Donation.items),
            selectinload(Donation.allocations).selectinload(Allocation.custody_checkpoints),
        )
        .where(Donation.id == donation_id)
    )
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if actor.primary_role == PrimaryRole.DONOR and donation.donor_user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to view this donation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if actor.primary_role == PrimaryRole.NGO_MEMBER:
        has_offer = actor.ngo_id is not None and any(
            alloc.ngo_id == actor.ngo_id for alloc in donation.allocations
        )
        if not has_offer:
            raise AppError(
                code="FORBIDDEN",
                message="You do not have permission to view this donation.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    expired_any = False
    for alloc in donation.allocations:
        if await enforce_lazy_expiry(db, alloc):
            expired_any = True
    if expired_any:
        await db.commit()
        await db.refresh(donation, attribute_names=["items", "status"])

    return await _enrich_donation_dto(db, donation, actor, settings)


@router.post("/{donation_id}/cancel", response_model=DonationDTO)
async def cancel_donation(
    donation_id: uuid.UUID,
    payload: DonationCancelRequest | None = Body(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DonationDTO | JSONResponse:
    """Cancel a donation before any pickup starts and release all reserved quantities."""
    route_key = f"POST:/api/v1/donations/{donation_id}/cancel"
    body = payload or DonationCancelRequest()
    payload_dict: dict[str, Any] = body.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        cached_status, cached_body = cached
        return JSONResponse(status_code=cached_status, content=cached_body)

    donation = await db.scalar(select(Donation).where(Donation.id == donation_id).with_for_update())
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if actor.primary_role != PrimaryRole.ADMIN and donation.donor_user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to cancel this donation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if donation.status not in _CANCELLABLE_DONATION_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Donation can no longer be cancelled after pickup has started.",
            status_code=status.HTTP_409_CONFLICT,
            details={"status": donation.status.value},
        )

    allocs = list(
        await db.scalars(
            select(Allocation)
            .where(Allocation.donation_id == donation_id)
            .order_by(Allocation.id.asc())
            .with_for_update()
        )
    )
    active = sorted(
        (a for a in allocs if a.status in _CANCELLABLE_ALLOCATION_STATUSES),
        key=lambda a: (str(a.donation_item_id), str(a.capacity_window_id)),
    )
    if any(a.status in {AllocationStatus.COLLECTED, AllocationStatus.IN_TRANSIT} for a in allocs):
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Donation has items already picked up and cannot be cancelled.",
            status_code=status.HTTP_409_CONFLICT,
        )

    from app.services.allocation import _release_allocation_reservation

    for alloc in active:
        alloc.status = AllocationStatus.CANCELLED
        alloc.rejection_reason = body.reason_code
        await _release_allocation_reservation(db, alloc)

    donation.status = DonationStatus.CANCELLED
    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="DONATION_CANCELLED",
            resource_type="DONATION",
            resource_id=donation.id,
            reason_code=body.reason_code,
            details={"note": body.note, "released_allocations": len(active)},
        )
    )
    db.add(
        OperationalException(
            reference_code=f"EXC-CANCEL-{uuid.uuid4().hex[:6].upper()}",
            severity="P3",
            category="DONATION_CANCELLED",
            status="OPEN",
            resource_type="DONATION",
            resource_id=donation.id,
            summary=(
                f"Donation {donation.reference_code} cancelled ({body.reason_code})"
                + (f": {body.note}" if body.note else ".")
            ),
        )
    )
    await db.flush()
    await db.refresh(donation, attribute_names=["items", "status", "updated_at"])
    dto = await _enrich_donation_dto(db, donation, actor, settings)
    await store_idempotency(
        db,
        actor.user_id,
        route_key,
        idempotency_key,
        payload_dict,
        status.HTTP_200_OK,
        dto.model_dump(mode="json"),
    )
    await db.commit()
    return dto


@router.get("/{donation_id}/audit-logs")
async def get_donation_audit_logs(
    donation_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    actor: AuthenticatedActor = Depends(
        require_roles(PrimaryRole.DONOR, PrimaryRole.NGO_MEMBER, PrimaryRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return audit rows for a donation and its allocations to its owner, matched NGO, or Admin."""
    donation = await db.scalar(select(Donation).where(Donation.id == donation_id))
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    alloc_ids = (
        await db.scalars(select(Allocation.id).where(Allocation.donation_id == donation_id))
    ).all()
    if actor.primary_role == PrimaryRole.DONOR and donation.donor_user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to view this donation audit trail.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if actor.primary_role == PrimaryRole.NGO_MEMBER:
        matched = bool(
            actor.ngo_id is not None
            and alloc_ids
            and await db.scalar(
                select(Allocation.id).where(
                    Allocation.donation_id == donation_id,
                    Allocation.ngo_id == actor.ngo_id,
                )
            )
        )
        if not matched:
            raise AppError(
                code="FORBIDDEN",
                message="You do not have permission to view this donation audit trail.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
    resource_ids = [donation.id, *alloc_ids]
    rows = list(
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.resource_id.in_(resource_ids))
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return {
        "items": [
            {
                "id": str(row.id),
                "actor_id": str(row.actor_id) if row.actor_id else None,
                "actor_role": row.actor_role,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": str(row.resource_id),
                "reason_code": row.reason_code,
                "details": row.details,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
        "count": len(rows),
        "limit": limit,
        "offset": offset,
    }


@router.post("/{donation_id}/matching-candidates", response_model=MatchingResponse)
async def get_matching_candidates(
    donation_id: uuid.UUID,
    payload: MatchingRequest = Body(default_factory=MatchingRequest),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MatchingResponse:
    """Evaluate verified recipients using hard time-feasibility filters and bounded split solver."""
    donation = await db.scalar(
        select(Donation).options(selectinload(Donation.items)).where(Donation.id == donation_id)
    )
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if actor.primary_role != PrimaryRole.ADMIN and donation.donor_user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="Only the donation owner or an Admin may request matching candidates.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if donation.status not in {
        DonationStatus.MATCHABLE,
        DonationStatus.OFFER_SENT,
        DonationStatus.ALLOCATED,
    }:
        raise AppError(
            code="DONATION_NOT_MATCHABLE",
            message="Donation is not in a matchable state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    donor_location = await db.scalar(select(Location).where(Location.id == donation.location_id))
    if donor_location is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation pickup location not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    window_rows = (
        await db.execute(
            select(NgoCapacityWindow, Ngo)
            .join(Ngo, Ngo.id == NgoCapacityWindow.ngo_id)
            .where(NgoCapacityWindow.is_active.is_(True))
        )
    ).all()

    ngo_ids = sorted({ngo.id for _, ngo in window_rows})
    ngo_locations_by_id: dict[uuid.UUID, Location] = {}
    if ngo_ids:
        loc_rows = (
            await db.scalars(
                select(Location)
                .where(Location.owner_type == "NGO", Location.owner_id.in_(ngo_ids))
                .order_by(Location.is_primary.desc(), Location.created_at.asc())
            )
        ).all()
        for loc in loc_rows:
            if loc.owner_id not in ngo_locations_by_id:
                ngo_locations_by_id[loc.owner_id] = loc

    records = [
        CandidateRecord(
            ngo=ngo,
            location=ngo_locations_by_id.get(ngo.id),
            window=window,
        )
        for window, ngo in window_rows
    ]

    route_service = RouteMatrixService(settings)
    merged_candidates: dict[tuple[uuid.UUID, uuid.UUID | None], MatchingCandidateDTO] = {}
    suggested_splits: dict[uuid.UUID, list[SuggestedSplitDTO]] = {}

    for item in donation.items:
        if payload.donation_item_id is not None and item.id != payload.donation_item_id:
            continue
        if (
            item.eligibility_status != EligibilityStatus.ELIGIBLE_FOR_MATCHING
            or item.remaining_quantity <= 0
        ):
            continue

        item_candidates = await evaluate_candidates_for_item(
            item=item,
            donor_location=donor_location,
            records=records,
            route_service=route_service,
            freshness_sla_minutes=payload.freshness_sla_minutes,
        )

        split_inputs = [
            SplitCandidateInput(
                ngo_id=cand.ngo_id,
                capacity_window_id=cand.capacity_window_id,
                display_name=cand.display_name,
                unit_code=cand.unit_code,
                remaining_capacity=cand.available_intake_capacity,
                minimum_quantity=cand.minimum_quantity,
                partial_acceptance_allowed=cand.partial_acceptance_allowed,
                score=cand.score,
            )
            for cand in item_candidates
            if cand.eligible and cand.capacity_window_id is not None and cand.unit_code is not None
        ]
        suggested_splits[item.id] = suggest_item_splits(
            donation_item_id=item.id,
            item_remaining_qty=item.remaining_quantity,
            candidates=split_inputs,
        )

        for cand in item_candidates:
            key = (cand.ngo_id, cand.capacity_window_id)
            existing = merged_candidates.get(key)
            if (
                existing is None
                or (cand.eligible and not existing.eligible)
                or (cand.eligible == existing.eligible and cand.score > existing.score)
            ):
                merged_candidates[key] = cand

    candidates_list = list(merged_candidates.values())
    if not payload.include_ineligible:
        candidates_list = [c for c in candidates_list if c.eligible]
    candidates_list.sort(key=lambda c: (not c.eligible, -c.score, c.distance_km))

    return MatchingResponse(
        donation_id=donation.id,
        candidates=candidates_list[: payload.max_results],
        suggested_splits=suggested_splits,
    )


@router.post(
    "/{donation_id}/allocations",
    response_model=list[AllocationOfferSummaryDTO],
    status_code=status.HTTP_201_CREATED,
)
async def create_donation_allocations(
    donation_id: uuid.UUID,
    payload: AllocationCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: AuthenticatedActor = Depends(require_roles(PrimaryRole.DONOR, PrimaryRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[AllocationOfferSummaryDTO | AllocationConfirmedDetailDTO] | JSONResponse:
    """Create atomic multi-recipient split allocation offers for a donation."""
    route_key = f"POST:/api/v1/donations/{donation_id}/allocations"
    payload_dict: dict[str, Any] = payload.model_dump(mode="json")
    cached = await check_idempotency(db, actor.user_id, route_key, idempotency_key, payload_dict)
    if cached is not None:
        cached_status, cached_body = cached
        return JSONResponse(status_code=cached_status, content=cached_body.get("allocations", []))

    allocations, _pins = await create_allocations(
        db, actor, donation_id, payload, settings=settings
    )

    item_ids = sorted({alloc.donation_item_id for alloc in allocations})
    items_by_id: dict[uuid.UUID, DonationItem] = {}
    if item_ids:
        item_rows = (
            await db.scalars(select(DonationItem).where(DonationItem.id.in_(item_ids)))
        ).all()
        items_by_id = {item.id: item for item in item_rows}

    donation = await db.scalar(select(Donation).where(Donation.id == donation_id))
    location = (
        await db.scalar(select(Location).where(Location.id == donation.location_id))
        if donation is not None
        else None
    )

    dtos = [
        to_stage_gated_dto(
            alloc,
            item=items_by_id.get(alloc.donation_item_id),
            location=location,
            include_confirmed_details=False,
        )
        for alloc in allocations
    ]

    if idempotency_key:
        await store_idempotency(
            db,
            actor.user_id,
            route_key,
            idempotency_key,
            payload_dict,
            status.HTTP_201_CREATED,
            {"allocations": [dto.model_dump(mode="json") for dto in dtos]},
        )
        await db.commit()

    return dtos
