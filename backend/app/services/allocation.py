"""Transactional multi-recipient allocation lifecycle and stage-gated DTO mapping."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor
from app.integrations.email import send_offer_notification_emails
from app.models.core import (
    Allocation,
    AllocationGroup,
    AuditLog,
    Donation,
    DonationItem,
    Location,
    Ngo,
    NgoCapacityWindow,
    NgoMembership,
    Notification,
    Profile,
)
from app.models.enums import (
    AllocationStatus,
    DonationStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    ThermalRegime,
    VerificationStatus,
)
from app.schemas.donations import (
    AllocationConfirmedDetailDTO,
    AllocationCreateRequest,
    AllocationOfferSummaryDTO,
    CustodyCheckpointDTO,
)
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

_SAFETY_BUFFER_BY_REGIME: dict[ThermalRegime, int] = {
    ThermalRegime.HOT_HOLDING: 25,
    ThermalRegime.CHILLED: 15,
    ThermalRegime.FROZEN: 15,
    ThermalRegime.AMBIENT: 10,
}

_CONFIRMED_DETAIL_STATUSES: frozenset[AllocationStatus] = frozenset(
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

_PRE_PICKUP_CANCELLABLE_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.OFFERED,
        AllocationStatus.ACCEPTED,
        AllocationStatus.AMENDMENT_REQUESTED,
        AllocationStatus.AMENDMENT_PENDING,
    }
)

_REJECTABLE_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.OFFERED,
        AllocationStatus.AMENDMENT_REQUESTED,
        AllocationStatus.AMENDMENT_PENDING,
    }
)

_AMENDMENT_PENDING_STATUSES: frozenset[AllocationStatus] = frozenset(
    {
        AllocationStatus.AMENDMENT_REQUESTED,
        AllocationStatus.AMENDMENT_PENDING,
    }
)


def generate_handover_pin() -> str:
    """Generate a cryptographically random 6-digit handover PIN."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_handover_pin(pin: str, secret: str) -> str:
    """Compute an HMAC-SHA256 hex digest for a 6-digit handover PIN."""
    return hmac.new(secret.encode("utf-8"), pin.encode("utf-8"), hashlib.sha256).hexdigest()


def derive_handover_pin(group_id: uuid.UUID, secret: str) -> str:
    """Derive a stable 6-digit PIN for an allocation group without storing plaintext.

    Only the server and authorized donor/admin callers can recompute the PIN. The NGO
    receives the PIN from the donor at pickup time, never from the offer response.
    """
    digest = hmac.new(
        secret.encode("utf-8"), f"group-pin:{group_id}".encode(), hashlib.sha256
    ).digest()
    value = int.from_bytes(digest[:8], "big") % 1_000_000
    return f"{value:06d}"


def _safety_buffer_for_regime(regime: ThermalRegime) -> int:
    return _SAFETY_BUFFER_BY_REGIME.get(regime, 15)


async def _release_allocation_reservation(
    db: AsyncSession,
    allocation: Allocation,
    quantity: int | None = None,
) -> None:
    """Release reserved quantity back to item, capacity window, and NGO in lock order."""
    release_qty = allocation.allocated_quantity if quantity is None else quantity
    if release_qty <= 0:
        return

    item = await db.scalar(
        select(DonationItem)
        .where(DonationItem.id == allocation.donation_item_id)
        .with_for_update()
    )
    window = await db.scalar(
        select(NgoCapacityWindow)
        .where(NgoCapacityWindow.id == allocation.capacity_window_id)
        .with_for_update()
    )
    ngo = await db.scalar(select(Ngo).where(Ngo.id == allocation.ngo_id).with_for_update())

    if item is not None:
        item.remaining_quantity = min(item.quantity_offered, item.remaining_quantity + release_qty)
    if window is not None:
        window.remaining_capacity = min(
            window.total_capacity, window.remaining_capacity + release_qty
        )
    if ngo is not None:
        ngo.available_intake_capacity = ngo.available_intake_capacity + release_qty

    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    if donation is not None and donation.status == DonationStatus.ALLOCATED:
        donation.status = DonationStatus.MATCHABLE


async def create_allocations(
    db: AsyncSession,
    actor: AuthenticatedActor,
    donation_id: uuid.UUID,
    payload: AllocationCreateRequest,
    settings: Settings | None = None,
) -> tuple[list[Allocation], dict[uuid.UUID, str]]:
    """Create split allocations atomically using deterministic ascending row-lock ordering.

    Locks ``donation_items`` ordered by ``id ASC`` first, then ``ngo_capacity_windows``
    ordered by ``ngo_id ASC, id ASC``, preventing PostgreSQL 40P01 deadlocks and
    cross-donation oversell. Returns created Allocation rows and a map of
    ``allocation_id -> plaintext_pin``.
    """
    cfg = settings or get_settings()
    now = datetime.now(UTC)

    donation = await db.scalar(select(Donation).where(Donation.id == donation_id))
    if donation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Donation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if actor.primary_role != PrimaryRole.ADMIN and donation.donor_user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="Only the donation owner or an Admin may create allocations.",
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

    sorted_item_ids = sorted({split.donation_item_id for split in payload.splits})
    locked_items = list(
        await db.scalars(
            select(DonationItem)
            .where(
                DonationItem.donation_id == donation_id,
                DonationItem.id.in_(sorted_item_ids),
            )
            .order_by(DonationItem.id.asc())
            .with_for_update()
        )
    )
    items_by_id: dict[uuid.UUID, DonationItem] = {item.id: item for item in locked_items}

    sorted_ngo_ids = sorted({split.ngo_id for split in payload.splits})
    explicit_window_ids = sorted(
        {
            split.capacity_window_id
            for split in payload.splits
            if split.capacity_window_id is not None
        }
    )
    if explicit_window_ids and all(s.capacity_window_id is not None for s in payload.splits):
        locked_windows = list(
            await db.scalars(
                select(NgoCapacityWindow)
                .where(NgoCapacityWindow.id.in_(explicit_window_ids))
                .order_by(NgoCapacityWindow.ngo_id.asc(), NgoCapacityWindow.id.asc())
                .with_for_update()
            )
        )
    else:
        locked_windows = list(
            await db.scalars(
                select(NgoCapacityWindow)
                .where(
                    NgoCapacityWindow.ngo_id.in_(sorted_ngo_ids),
                    NgoCapacityWindow.is_active.is_(True),
                )
                .order_by(NgoCapacityWindow.ngo_id.asc(), NgoCapacityWindow.id.asc())
                .with_for_update()
            )
        )
    windows_by_id: dict[uuid.UUID, NgoCapacityWindow] = {w.id: w for w in locked_windows}

    locked_ngos = list(
        await db.scalars(
            select(Ngo).where(Ngo.id.in_(sorted_ngo_ids)).order_by(Ngo.id.asc()).with_for_update()
        )
    )
    ngos_by_id: dict[uuid.UUID, Ngo] = {ngo.id: ngo for ngo in locked_ngos}

    created_allocations: list[Allocation] = []
    plaintext_pins: dict[uuid.UUID, str] = {}

    group_ids_by_ngo: dict[uuid.UUID, uuid.UUID] = {}
    pins_by_ngo: dict[uuid.UUID, str] = {}
    group_hash_by_ngo: dict[uuid.UUID, str] = {}
    for ngo_id in sorted_ngo_ids:
        group_id = uuid.uuid4()
        pin = derive_handover_pin(group_id, cfg.handover_pin_hmac_secret)
        pin_hash = hash_handover_pin(pin, cfg.handover_pin_hmac_secret)
        group_ids_by_ngo[ngo_id] = group_id
        pins_by_ngo[ngo_id] = pin
        group_hash_by_ngo[ngo_id] = pin_hash
        db.add(
            AllocationGroup(
                id=group_id,
                donation_id=donation.id,
                ngo_id=ngo_id,
                handover_pin_hash=pin_hash,
                collector_token=secrets.token_urlsafe(32),
            )
        )

    for split in payload.splits:
        item = items_by_id.get(split.donation_item_id)
        if item is None:
            raise AppError(
                code="NOT_FOUND",
                message="Donation item not found for this donation.",
                status_code=status.HTTP_404_NOT_FOUND,
                details={"donation_item_id": str(split.donation_item_id)},
            )
        if now >= item.last_suitable_consumption_time:
            raise AppError(
                code="DONATION_EXPIRED",
                message="Donation item has passed its last suitable consumption time.",
                status_code=status.HTTP_409_CONFLICT,
                details={"donation_item_id": str(item.id)},
            )

        ngo = ngos_by_id.get(split.ngo_id)
        if ngo is None:
            raise AppError(
                code="NOT_FOUND",
                message="Recipient organisation not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                details={"ngo_id": str(split.ngo_id)},
            )
        if (
            ngo.verification_status != VerificationStatus.VERIFIED
            or ngo.operational_status != OperationalStatus.ACTIVE
        ):
            raise AppError(
                code="NGO_NOT_VERIFIED",
                message="Recipient organisation must be VERIFIED and ACTIVE.",
                status_code=status.HTTP_409_CONFLICT,
                details={"ngo_id": str(ngo.id)},
            )

        window: NgoCapacityWindow | None = None
        if split.capacity_window_id is not None:
            window = windows_by_id.get(split.capacity_window_id)
        else:
            for candidate_w in locked_windows:
                if (
                    candidate_w.ngo_id == ngo.id
                    and candidate_w.unit_code == split.unit_code
                    and candidate_w.is_active
                ):
                    window = candidate_w
                    break

        if window is None or window.ngo_id != ngo.id or not window.is_active:
            raise AppError(
                code="NGO_CAPACITY_STALE",
                message="Active capacity window not found for recipient.",
                status_code=status.HTTP_409_CONFLICT,
                details={"ngo_id": str(ngo.id)},
            )
        if window.window_end < now:
            raise AppError(
                code="NGO_CAPACITY_STALE",
                message="Recipient capacity window has expired.",
                status_code=status.HTTP_409_CONFLICT,
                details={"capacity_window_id": str(window.id)},
            )

        if item.unit_code != split.unit_code or window.unit_code != split.unit_code:
            raise AppError(
                code="UNIT_MISMATCH",
                message=(
                    "Allocation unit_code must match both donation item and NGO capacity window."
                ),
                status_code=status.HTTP_409_CONFLICT,
                details={
                    "item_unit": item.unit_code.value,
                    "window_unit": window.unit_code.value,
                    "requested_unit": split.unit_code.value,
                },
            )

        if split.allocated_quantity < window.minimum_quantity:
            raise AppError(
                code="NGO_MINIMUM_NOT_MET",
                message="Allocated quantity is below the recipient minimum quantity.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                details={
                    "minimum_quantity": window.minimum_quantity,
                    "requested": split.allocated_quantity,
                },
            )

        if item.remaining_quantity < split.allocated_quantity:
            raise AppError(
                code="ALLOCATION_QUANTITY_EXCEEDED",
                message="Requested allocation exceeds remaining item quantity.",
                status_code=status.HTTP_409_CONFLICT,
                details={
                    "item_id": str(item.id),
                    "available": item.remaining_quantity,
                    "requested": split.allocated_quantity,
                    "unit": item.unit_code.value,
                },
            )

        if (
            window.remaining_capacity < split.allocated_quantity
            or ngo.available_intake_capacity < split.allocated_quantity
        ):
            raise AppError(
                code="NGO_CAPACITY_EXCEEDED",
                message="Requested allocation exceeds recipient available intake capacity.",
                status_code=status.HTTP_409_CONFLICT,
                details={
                    "ngo_id": str(ngo.id),
                    "window_remaining": window.remaining_capacity,
                    "ngo_available": ngo.available_intake_capacity,
                    "requested": split.allocated_quantity,
                },
            )

        safety_buffer = _safety_buffer_for_regime(item.thermal_regime)
        t_dispatch = 10
        t_pickup = 15
        t_travel = 15
        t_handover = 10
        t_total = t_dispatch + t_pickup + t_travel + t_handover
        time_feasible = (
            now + timedelta(minutes=t_total + safety_buffer)
        ) <= item.last_suitable_consumption_time
        offer_expires_at = min(
            now + timedelta(minutes=payload.response_ttl_minutes),
            item.last_suitable_consumption_time - timedelta(minutes=safety_buffer),
        )
        if offer_expires_at <= now:
            raise AppError(
                code="DONATION_EXPIRED",
                message="Remaining shelf-life window is insufficient for an offer.",
                status_code=status.HTTP_409_CONFLICT,
                details={"donation_item_id": str(item.id)},
            )

        item.remaining_quantity -= split.allocated_quantity
        window.remaining_capacity -= split.allocated_quantity
        ngo.available_intake_capacity -= split.allocated_quantity

        pin = pins_by_ngo[ngo.id]
        pin_hash = group_hash_by_ngo[ngo.id]
        alloc_id = uuid.uuid4()

        allocation = Allocation(
            id=alloc_id,
            group_id=group_ids_by_ngo[ngo.id],
            donation_id=donation.id,
            donation_item_id=item.id,
            ngo_id=ngo.id,
            capacity_window_id=window.id,
            unit_code=split.unit_code,
            allocated_quantity=split.allocated_quantity,
            status=AllocationStatus.OFFERED,
            t_dispatch_min=t_dispatch,
            t_pickup_min=t_pickup,
            t_travel_min=t_travel,
            t_handover_min=t_handover,
            t_total_min=t_total,
            safety_buffer_min=safety_buffer,
            time_feasible=time_feasible,
            handover_pin_hash=pin_hash,
            response_deadline_at=offer_expires_at,
        )
        db.add(allocation)
        created_allocations.append(allocation)
        plaintext_pins[alloc_id] = pin

        db.add(
            AuditLog(
                actor_id=actor.user_id,
                actor_role=actor.primary_role.value,
                action="ALLOCATION_CREATED",
                resource_type="ALLOCATION",
                resource_id=alloc_id,
                details={
                    "donation_id": str(donation.id),
                    "ngo_id": str(ngo.id),
                    "quantity": split.allocated_quantity,
                    "unit_code": split.unit_code.value,
                },
            )
        )

    all_items = list(
        await db.scalars(select(DonationItem).where(DonationItem.donation_id == donation.id))
    )
    if all_items and all(i.remaining_quantity == 0 for i in all_items):
        donation.status = DonationStatus.ALLOCATED
    else:
        donation.status = DonationStatus.OFFER_SENT

    ngo_members = list(
        await db.scalars(
            select(NgoMembership).where(
                NgoMembership.ngo_id.in_(sorted_ngo_ids),
                NgoMembership.membership_status == MembershipStatus.ACTIVE,
            )
        )
    )
    for member in ngo_members:
        db.add(
            Notification(
                user_id=member.user_id,
                event_type="ALLOCATION_OFFERED",
                title="New surplus food offer",
                body=(
                    f"An allocation offer for donation {donation.reference_code} "
                    "is awaiting response."
                ),
                resource_type="DONATION",
                resource_id=donation.id,
            )
        )
    member_ids = sorted({member.user_id for member in ngo_members})
    member_profiles = (
        list(await db.scalars(select(Profile).where(Profile.id.in_(member_ids))))
        if member_ids
        else []
    )

    await db.commit()
    await send_offer_notification_emails(
        cfg,
        recipients=[
            (profile.email, profile.display_name)
            for profile in member_profiles
            if profile.email
        ],
        donation_reference=donation.reference_code,
    )
    for alloc in created_allocations:
        await db.refresh(alloc)
    return created_allocations, plaintext_pins


async def enforce_lazy_expiry(
    db: AsyncSession,
    allocation: Allocation,
    now: datetime | None = None,
) -> bool:
    """Expire an OFFERED allocation if past response_deadline_at and release its reservations."""
    current = now or datetime.now(UTC)
    if (
        allocation.status == AllocationStatus.OFFERED
        and current > allocation.response_deadline_at
    ):
        allocation.status = AllocationStatus.EXPIRED
        await _release_allocation_reservation(db, allocation)
        db.add(
            AuditLog(
                actor_id=None,
                actor_role="SYSTEM",
                action="ALLOCATION_EXPIRED",
                resource_type="ALLOCATION",
                resource_id=allocation.id,
                details={"response_deadline_at": allocation.response_deadline_at.isoformat()},
            )
        )
        await db.flush()
        return True
    return False


async def sweep_expired_offers(
    db: AsyncSession,
    now: datetime | None = None,
) -> list[uuid.UUID]:
    """Sweep all expired OFFERED allocations and return their IDs."""
    current = now or datetime.now(UTC)
    expired_candidates = list(
        await db.scalars(
            select(Allocation)
            .where(
                Allocation.status == AllocationStatus.OFFERED,
                Allocation.response_deadline_at < current,
            )
            .order_by(Allocation.id.asc())
            .with_for_update(skip_locked=True)
        )
    )
    expired_ids: list[uuid.UUID] = []
    for alloc in expired_candidates:
        if await enforce_lazy_expiry(db, alloc, now=current):
            expired_ids.append(alloc.id)
    if expired_ids:
        await db.commit()
    return expired_ids


async def _load_allocation_for_update(
    db: AsyncSession, allocation_id: uuid.UUID
) -> Allocation:
    allocation = await db.scalar(
        select(Allocation).where(Allocation.id == allocation_id).with_for_update()
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return allocation


def _assert_ngo_actor(actor: AuthenticatedActor, ngo_id: uuid.UUID) -> None:
    if actor.primary_role == PrimaryRole.ADMIN:
        return
    if actor.ngo_id != ngo_id:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to act on this NGO allocation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


async def accept_allocation(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    pickup_owner_id: uuid.UUID | None = None,
) -> Allocation:
    """Accept an OFFERED allocation after enforcing lazy expiry and NGO ownership."""
    now = datetime.now(UTC)
    allocation = await _load_allocation_for_update(db, allocation_id)
    _assert_ngo_actor(actor, allocation.ngo_id)

    if await enforce_lazy_expiry(db, allocation, now=now):
        await db.commit()
        raise AppError(
            code="OFFER_EXPIRED",
            message="Allocation offer has expired and can no longer be accepted.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if allocation.status != AllocationStatus.OFFERED:
        raise AppError(
            code="ALLOCATION_ALREADY_RESPONDED",
            message="Allocation is no longer in OFFERED state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    allocation.status = AllocationStatus.ACCEPTED
    allocation.accepted_at = now
    allocation.pickup_owner_id = pickup_owner_id or actor.user_id

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_ACCEPTED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={"pickup_owner_id": str(allocation.pickup_owner_id)},
        )
    )
    await db.commit()
    await db.refresh(allocation)
    return allocation


async def reject_allocation(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    reason_code: str | None = None,
) -> Allocation:
    """Reject an offered/pending allocation and release reserved quantities."""
    allocation = await _load_allocation_for_update(db, allocation_id)
    _assert_ngo_actor(actor, allocation.ngo_id)

    if allocation.status not in _REJECTABLE_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Allocation cannot be rejected from its current state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    allocation.status = AllocationStatus.REJECTED
    allocation.rejection_reason = reason_code
    await _release_allocation_reservation(db, allocation)

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_REJECTED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            reason_code=reason_code,
        )
    )
    await db.commit()
    await db.refresh(allocation)
    return allocation


async def cancel_allocation(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    reason_code: str | None = None,
) -> Allocation:
    """Cancel a pre-pickup allocation and release reserved quantities back to the pool."""
    allocation = await _load_allocation_for_update(db, allocation_id)
    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    is_donor = donation is not None and donation.donor_user_id == actor.user_id
    is_ngo = actor.ngo_id == allocation.ngo_id
    if actor.primary_role != PrimaryRole.ADMIN and not is_donor and not is_ngo:
        raise AppError(
            code="FORBIDDEN",
            message="You do not have permission to cancel this allocation.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if allocation.status not in _PRE_PICKUP_CANCELLABLE_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Only pre-pickup allocations can be cancelled.",
            status_code=status.HTTP_409_CONFLICT,
        )

    allocation.status = AllocationStatus.CANCELLED
    allocation.rejection_reason = reason_code
    await _release_allocation_reservation(db, allocation)

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_CANCELLED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            reason_code=reason_code,
        )
    )
    await db.commit()
    await db.refresh(allocation)
    return allocation


async def propose_amendment(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    amended_quantity: int,
    reason: str | None = None,
) -> Allocation:
    """Propose a smaller partial-acceptance quantity (OFFERED -> AMENDMENT_REQUESTED)."""
    now = datetime.now(UTC)
    allocation = await _load_allocation_for_update(db, allocation_id)
    _assert_ngo_actor(actor, allocation.ngo_id)

    if await enforce_lazy_expiry(db, allocation, now=now):
        await db.commit()
        raise AppError(
            code="OFFER_EXPIRED",
            message="Allocation offer has expired.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if allocation.status != AllocationStatus.OFFERED:
        raise AppError(
            code="ALLOCATION_ALREADY_RESPONDED",
            message="Allocation is no longer in OFFERED state.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if amended_quantity <= 0 or amended_quantity >= allocation.allocated_quantity:
        raise AppError(
            code="INVALID_AMENDMENT_QUANTITY",
            message="Amended quantity must be positive and smaller than allocated_quantity.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    window = await db.scalar(
        select(NgoCapacityWindow).where(NgoCapacityWindow.id == allocation.capacity_window_id)
    )
    if window is not None:
        if not window.partial_acceptance_allowed:
            raise AppError(
                code="PARTIAL_ACCEPTANCE_NOT_ALLOWED",
                message="Partial acceptance is not enabled on this capacity window.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if amended_quantity < window.minimum_quantity:
            raise AppError(
                code="NGO_MINIMUM_NOT_MET",
                message="Amended quantity is below the NGO minimum quantity.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    allocation.status = AllocationStatus.AMENDMENT_REQUESTED
    allocation.amended_quantity = amended_quantity
    allocation.rejection_reason = reason

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action="ALLOCATION_AMENDMENT_PROPOSED",
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={"amended_quantity": amended_quantity, "reason": reason},
        )
    )
    await db.commit()
    await db.refresh(allocation)
    return allocation


async def confirm_amendment(
    db: AsyncSession,
    actor: AuthenticatedActor,
    allocation_id: uuid.UUID,
    approve: bool,
    note: str | None = None,
) -> Allocation:
    """Donor confirms or declines an NGO partial-quantity amendment."""
    now = datetime.now(UTC)
    allocation = await _load_allocation_for_update(db, allocation_id)
    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    if actor.primary_role != PrimaryRole.ADMIN and (
        donation is None or donation.donor_user_id != actor.user_id
    ):
        raise AppError(
            code="FORBIDDEN",
            message="Only the donor or an Admin may confirm an amendment.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if allocation.status not in _AMENDMENT_PENDING_STATUSES:
        raise AppError(
            code="INVALID_STATE_TRANSITION",
            message="Allocation does not have a pending amendment.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if approve:
        amended = allocation.amended_quantity
        if amended is None or amended <= 0 or amended > allocation.allocated_quantity:
            raise AppError(
                code="INVALID_AMENDMENT_QUANTITY",
                message="Pending amended quantity is invalid.",
                status_code=status.HTTP_409_CONFLICT,
            )
        delta = allocation.allocated_quantity - amended
        allocation.allocated_quantity = amended
        allocation.status = AllocationStatus.ACCEPTED
        allocation.donor_confirmed_at = now
        allocation.accepted_at = now
        if delta > 0:
            await _release_allocation_reservation(db, allocation, quantity=delta)
        action = "ALLOCATION_AMENDMENT_CONFIRMED"
    else:
        allocation.status = AllocationStatus.CANCELLED
        allocation.rejection_reason = note
        await _release_allocation_reservation(db, allocation)
        action = "ALLOCATION_AMENDMENT_DECLINED"

    db.add(
        AuditLog(
            actor_id=actor.user_id,
            actor_role=actor.primary_role.value,
            action=action,
            resource_type="ALLOCATION",
            resource_id=allocation.id,
            details={"approve": approve, "note": note},
        )
    )
    await db.commit()
    await db.refresh(allocation)
    return allocation


def to_stage_gated_dto(
    allocation: Allocation,
    *,
    item: DonationItem | None = None,
    location: Location | None = None,
    donor_profile: Profile | None = None,
    approx_distance_km: float | None = None,
    include_confirmed_details: bool | None = None,
) -> AllocationOfferSummaryDTO | AllocationConfirmedDetailDTO:
    """Map an Allocation to a stage-gated DTO, hiding exact address/phone before ACCEPTED."""
    is_confirmed = (
        include_confirmed_details
        if include_confirmed_details is not None
        else (
            allocation.status in _CONFIRMED_DETAIL_STATUSES
            and allocation.pickup_owner_id is not None
        )
    )

    base_kwargs = {
        "id": allocation.id,
        "group_id": allocation.group_id,
        "donation_id": allocation.donation_id,
        "donation_item_id": allocation.donation_item_id,
        "ngo_id": allocation.ngo_id,
        "capacity_window_id": allocation.capacity_window_id,
        "status": allocation.status,
        "unit_code": allocation.unit_code,
        "allocated_quantity": allocation.allocated_quantity,
        "amended_quantity": allocation.amended_quantity,
        "item_name": item.name if item is not None else None,
        "thermal_regime": item.thermal_regime if item is not None else None,
        "coarse_locality": location.locality if location is not None else None,
        "coarse_city": location.city if location is not None else None,
        "approx_distance_km": approx_distance_km,
        "t_dispatch_min": allocation.t_dispatch_min,
        "t_pickup_min": allocation.t_pickup_min,
        "t_travel_min": allocation.t_travel_min,
        "t_handover_min": allocation.t_handover_min,
        "t_total_min": allocation.t_total_min,
        "safety_buffer_min": allocation.safety_buffer_min,
        "time_feasible": allocation.time_feasible,
        "response_deadline_at": allocation.response_deadline_at,
        "created_at": allocation.created_at,
    }

    if not is_confirmed:
        return AllocationOfferSummaryDTO(**base_kwargs)

    checkpoints = [
        CustodyCheckpointDTO.model_validate(cp) for cp in (allocation.custody_checkpoints or [])
    ]
    return AllocationConfirmedDetailDTO(
        **base_kwargs,
        pickup_owner_id=allocation.pickup_owner_id,
        accepted_at=allocation.accepted_at,
        donor_confirmed_at=allocation.donor_confirmed_at,
        collected_at=allocation.collected_at,
        received_at=allocation.received_at,
        received_quantity=allocation.received_quantity,
        exact_address=location.address_line_1 if location is not None else None,
        postal_code=location.postal_code if location is not None else None,
        latitude=location.latitude if location is not None else None,
        longitude=location.longitude if location is not None else None,
        donor_contact_name=donor_profile.display_name if donor_profile is not None else None,
        donor_contact_phone=donor_profile.phone if donor_profile is not None else None,
        custody_checkpoints=checkpoints,
    )


async def get_allocation_with_context(
    db: AsyncSession, allocation_id: uuid.UUID
) -> tuple[Allocation, DonationItem | None, Location | None, Profile | None]:
    """Load an allocation with its item, pickup location, and donor profile for DTO mapping."""
    allocation = await db.scalar(
        select(Allocation)
        .options(selectinload(Allocation.custody_checkpoints))
        .where(Allocation.id == allocation_id)
    )
    if allocation is None:
        raise AppError(
            code="NOT_FOUND",
            message="Allocation not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    item = await db.scalar(
        select(DonationItem).where(DonationItem.id == allocation.donation_item_id)
    )
    donation = await db.scalar(select(Donation).where(Donation.id == allocation.donation_id))
    location: Location | None = None
    donor_profile: Profile | None = None
    if donation is not None:
        location = await db.scalar(select(Location).where(Location.id == donation.location_id))
        donor_profile = await db.scalar(
            select(Profile).where(Profile.id == donation.donor_user_id)
        )
    return allocation, item, location, donor_profile
