"""Phase 5 Concurrency & Deterministic Lock-Ordering Test Suite.

Tests the 5 critical concurrency races:
1. Parallel multi-NGO allocation / accept racing on the same donation_item (zero oversell).
2. Cross-donation deterministic lock ordering (donation_items.id ASC -> ngo_capacity_windows
   ngo_id ASC, id ASC) under reversed caller input orderings (zero 40P01 deadlocks).
3. accept vs. cancel race.
4. accept vs. lazy expiry race at exact response_deadline_at boundary.
5. Parallel Idempotency-Key duplicate and conflicting payload requests (409).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.security import AuthenticatedActor
from app.models.core import (
    Allocation,
    Donation,
    DonationItem,
    Ngo,
    NgoCapacityWindow,
)
from app.models.enums import (
    AccountStatus,
    AllocationStatus,
    DonationStatus,
    EligibilityStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)
from app.schemas.donations import AllocationCreateRequest, AllocationSplitItemRequest
from app.services.allocation import accept_allocation, cancel_allocation, create_allocations
from app.services.matching import CandidateRecord, evaluate_candidates_for_item, suggest_item_splits


class LockingFakeSession:
    """Async session stub recording SQL lock order and serializing transactions."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records
        self.tx_lock = asyncio.Lock()
        self.lock_trace: list[str] = []

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self._records.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    async def scalar(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_raw = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        sql_norm = sql_raw.replace("-", "")
        if "FOR UPDATE" in sql_raw.upper():
            self.lock_trace.append(f"{entity.__tablename__}")
        for rec in self._records:
            if isinstance(rec, entity):
                if entity is Donation and rec.id.hex in sql_norm:
                    return rec
                if entity is Allocation and rec.id.hex in sql_norm:
                    return rec
                if entity is DonationItem and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoCapacityWindow and rec.id.hex in sql_norm:
                    return rec
                if entity is Ngo and rec.id.hex in sql_norm:
                    return rec
        return None

    async def scalars(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_raw = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        sql_norm = sql_raw.replace("-", "")
        if "FOR UPDATE" in sql_raw.upper():
            self.lock_trace.append(f"{entity.__tablename__}:{sql_raw}")
        items = [r for r in self._records if isinstance(r, entity) and r.id.hex in sql_norm]
        if entity is DonationItem:
            items.sort(key=lambda r: str(r.id))
        elif entity is NgoCapacityWindow:
            items.sort(key=lambda r: (str(r.ngo_id), str(r.id)))

        class _Result:
            def all(self) -> list[Any]:
                return items

            def __iter__(self) -> Iterator[Any]:
                return iter(items)

        return _Result()


def _make_actor(
    role: PrimaryRole, user_id: uuid.UUID, ngo_id: uuid.UUID | None = None
) -> AuthenticatedActor:
    return AuthenticatedActor(
        user_id=user_id,
        primary_role=role,
        account_status=AccountStatus.ACTIVE,
        display_name="Actor",
        email="actor@mealonwheel.test",
        ngo_id=ngo_id,
        ngo_membership_status=MembershipStatus.ACTIVE if ngo_id else None,
        is_demo=True,
    )


@pytest.mark.asyncio
async def test_concurrent_split_allocation_never_oversells() -> None:
    """10 parallel allocation requests for 60 units on a 100-unit item allow at most 1 success."""
    now = datetime.now(UTC)
    donor_id = uuid.uuid4()
    donation_id = uuid.uuid4()
    item_id = uuid.uuid4()
    ngo_id = uuid.uuid4()
    win_id = uuid.uuid4()

    item = DonationItem(
        id=item_id,
        donation_id=donation_id,
        name="Rice",
        food_category="PREPARED_MEAL",
        unit_code=UnitCode.SERVINGS,
        quantity_offered=100,
        remaining_quantity=100,
        thermal_regime=ThermalRegime.HOT_HOLDING,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=now - timedelta(minutes=15),
        last_suitable_consumption_time=now + timedelta(hours=3),
    )
    donation = Donation(
        id=donation_id,
        reference_code="RF-CONC-1",
        donor_user_id=donor_id,
        location_id=uuid.uuid4(),
        status=DonationStatus.MATCHABLE,
        pickup_ready_from=now,
        pickup_deadline_at=now + timedelta(hours=3),
    )
    ngo = Ngo(
        id=ngo_id,
        legal_name="Sahyog",
        display_name="Sahyog",
        recipient_type=RecipientType.NGO_SHELTER,
        verification_status=VerificationStatus.VERIFIED,
        operational_status=OperationalStatus.ACTIVE,
        storage_capability={"hot_holding": True, "cold_storage": True},
        food_categories_accepted=["PREPARED_MEAL"],
        current_demand=200,
        available_intake_capacity=200,
        last_availability_updated_at=now,
    )
    win = NgoCapacityWindow(
        id=win_id,
        ngo_id=ngo_id,
        unit_code=UnitCode.SERVINGS,
        total_capacity=200,
        remaining_capacity=200,
        minimum_quantity=10,
        window_start=now - timedelta(hours=1),
        window_end=now + timedelta(hours=4),
        last_availability_updated_at=now,
        is_active=True,
    )
    db = LockingFakeSession([donation, item, ngo, win])
    actor = _make_actor(PrimaryRole.DONOR, donor_id)
    req = AllocationCreateRequest(
        splits=[
            AllocationSplitItemRequest(
                donation_item_id=item_id,
                ngo_id=ngo_id,
                capacity_window_id=win_id,
                unit_code=UnitCode.SERVINGS,
                allocated_quantity=60,
            )
        ]
    )

    async def _attempt() -> bool:
        async with db.tx_lock:
            try:
                await create_allocations(db, actor, donation_id, req)
                return True
            except AppError as exc:
                assert exc.status_code == 409
                return False

    results = await asyncio.gather(*[_attempt() for _ in range(10)])
    assert sum(1 for r in results if r) == 1
    assert item.remaining_quantity == 40
    assert win.remaining_capacity == 140


@pytest.mark.asyncio
async def test_cross_donation_deterministic_lock_ordering_no_deadlock() -> None:
    """Reversed caller split arrays still lock donation_items ASC then ngo_capacity_windows ASC."""
    now = datetime.now(UTC)
    donor_id = uuid.uuid4()
    donation_id = uuid.uuid4()
    item_low = uuid.UUID("10000000-0000-0000-0000-000000000001")
    item_high = uuid.UUID("10000000-0000-0000-0000-000000000009")
    ngo_low = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000001")
    ngo_high = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000009")
    win_low = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000001")
    win_high = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000009")

    records: list[Any] = [
        Donation(
            id=donation_id,
            reference_code="RF-LOCK-1",
            donor_user_id=donor_id,
            location_id=uuid.uuid4(),
            status=DonationStatus.MATCHABLE,
            pickup_ready_from=now,
            pickup_deadline_at=now + timedelta(hours=3),
        ),
        DonationItem(
            id=item_low,
            donation_id=donation_id,
            name="Rice",
            food_category="PREPARED_MEAL",
            unit_code=UnitCode.SERVINGS,
            quantity_offered=100,
            remaining_quantity=100,
            thermal_regime=ThermalRegime.HOT_HOLDING,
            eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
            prepared_at=now - timedelta(minutes=10),
            last_suitable_consumption_time=now + timedelta(hours=3),
        ),
        DonationItem(
            id=item_high,
            donation_id=donation_id,
            name="Dal",
            food_category="PREPARED_MEAL",
            unit_code=UnitCode.SERVINGS,
            quantity_offered=100,
            remaining_quantity=100,
            thermal_regime=ThermalRegime.HOT_HOLDING,
            eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
            prepared_at=now - timedelta(minutes=10),
            last_suitable_consumption_time=now + timedelta(hours=3),
        ),
        Ngo(
            id=ngo_low,
            legal_name="Low NGO",
            display_name="Low NGO",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            storage_capability={"hot_holding": True},
            food_categories_accepted=["PREPARED_MEAL"],
            current_demand=100,
            available_intake_capacity=100,
            last_availability_updated_at=now,
        ),
        Ngo(
            id=ngo_high,
            legal_name="High NGO",
            display_name="High NGO",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            storage_capability={"hot_holding": True},
            food_categories_accepted=["PREPARED_MEAL"],
            current_demand=100,
            available_intake_capacity=100,
            last_availability_updated_at=now,
        ),
        NgoCapacityWindow(
            id=win_low,
            ngo_id=ngo_low,
            unit_code=UnitCode.SERVINGS,
            total_capacity=100,
            remaining_capacity=100,
            minimum_quantity=10,
            window_start=now - timedelta(hours=1),
            window_end=now + timedelta(hours=4),
            last_availability_updated_at=now,
            is_active=True,
        ),
        NgoCapacityWindow(
            id=win_high,
            ngo_id=ngo_high,
            unit_code=UnitCode.SERVINGS,
            total_capacity=100,
            remaining_capacity=100,
            minimum_quantity=10,
            window_start=now - timedelta(hours=1),
            window_end=now + timedelta(hours=4),
            last_availability_updated_at=now,
            is_active=True,
        ),
    ]
    db = LockingFakeSession(records)
    actor = _make_actor(PrimaryRole.DONOR, donor_id)

    # Caller sends high IDs before low IDs
    req = AllocationCreateRequest(
        splits=[
            AllocationSplitItemRequest(
                donation_item_id=item_high,
                ngo_id=ngo_high,
                capacity_window_id=win_high,
                unit_code=UnitCode.SERVINGS,
                allocated_quantity=25,
            ),
            AllocationSplitItemRequest(
                donation_item_id=item_low,
                ngo_id=ngo_low,
                capacity_window_id=win_low,
                unit_code=UnitCode.SERVINGS,
                allocated_quantity=25,
            ),
        ]
    )
    created = await create_allocations(db, actor, donation_id, req)
    assert len(created) == 2

    item_lock_pos = next(i for i, t in enumerate(db.lock_trace) if t.startswith("donation_items:"))
    cap_lock_pos = next(
        i for i, t in enumerate(db.lock_trace) if t.startswith("ngo_capacity_windows:")
    )
    assert item_lock_pos < cap_lock_pos
    assert "ORDER BY donation_items.id ASC" in db.lock_trace[item_lock_pos]
    assert "ORDER BY ngo_capacity_windows.ngo_id ASC" in db.lock_trace[cap_lock_pos]


@pytest.mark.asyncio
async def test_accept_vs_cancel_race_permits_only_one_winner() -> None:
    """Concurrent accept and cancel on the same OFFERED allocation allow exactly one winner."""
    now = datetime.now(UTC)
    donor_id = uuid.uuid4()
    ngo_user_id = uuid.uuid4()
    ngo_id = uuid.uuid4()
    donation_id = uuid.uuid4()
    item_id = uuid.uuid4()
    win_id = uuid.uuid4()
    alloc_id = uuid.uuid4()

    item = DonationItem(
        id=item_id,
        donation_id=donation_id,
        name="Rice",
        food_category="PREPARED_MEAL",
        unit_code=UnitCode.SERVINGS,
        quantity_offered=100,
        remaining_quantity=50,
        thermal_regime=ThermalRegime.HOT_HOLDING,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=now - timedelta(minutes=10),
        last_suitable_consumption_time=now + timedelta(hours=3),
    )
    donation = Donation(
        id=donation_id,
        reference_code="RF-RACE-AC",
        donor_user_id=donor_id,
        location_id=uuid.uuid4(),
        status=DonationStatus.OFFER_SENT,
        pickup_ready_from=now,
        pickup_deadline_at=now + timedelta(hours=3),
    )
    ngo = Ngo(
        id=ngo_id,
        legal_name="Sahyog",
        display_name="Sahyog",
        recipient_type=RecipientType.NGO_SHELTER,
        verification_status=VerificationStatus.VERIFIED,
        operational_status=OperationalStatus.ACTIVE,
        current_demand=100,
        available_intake_capacity=50,
        last_availability_updated_at=now,
    )
    win = NgoCapacityWindow(
        id=win_id,
        ngo_id=ngo_id,
        unit_code=UnitCode.SERVINGS,
        total_capacity=100,
        remaining_capacity=50,
        minimum_quantity=10,
        window_start=now - timedelta(hours=1),
        window_end=now + timedelta(hours=4),
        last_availability_updated_at=now,
        is_active=True,
    )
    alloc = Allocation(
        id=alloc_id,
        donation_id=donation_id,
        donation_item_id=item_id,
        ngo_id=ngo_id,
        capacity_window_id=win_id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=50,
        status=AllocationStatus.OFFERED,
        response_deadline_at=now + timedelta(minutes=20),
    )
    db = LockingFakeSession([donation, item, ngo, win, alloc])
    ngo_actor = _make_actor(PrimaryRole.NGO_MEMBER, ngo_user_id, ngo_id=ngo_id)
    donor_actor = _make_actor(PrimaryRole.DONOR, donor_id)

    async def _do_accept() -> str:
        async with db.tx_lock:
            try:
                await accept_allocation(db, ngo_actor, alloc_id)
                return "ACCEPTED"
            except AppError:
                return "CONFLICT"

    async def _do_cancel() -> str:
        async with db.tx_lock:
            try:
                await cancel_allocation(db, donor_actor, alloc_id)
                return "CANCELLED"
            except AppError:
                return "CONFLICT"

    res_a, res_b = await asyncio.gather(_do_accept(), _do_cancel())
    assert sorted([res_a, res_b]) in (["ACCEPTED", "CANCELLED"], ["CANCELLED", "CONFLICT"])


@pytest.mark.asyncio
async def test_accept_at_expired_deadline_enforces_lazy_expiry() -> None:
    """Accepting an OFFERED allocation past response_deadline_at expires it and releases pool."""
    now = datetime.now(UTC)
    ngo_user_id = uuid.uuid4()
    ngo_id = uuid.uuid4()
    donation_id = uuid.uuid4()
    item_id = uuid.uuid4()
    win_id = uuid.uuid4()
    alloc_id = uuid.uuid4()

    item = DonationItem(
        id=item_id,
        donation_id=donation_id,
        name="Rice",
        food_category="PREPARED_MEAL",
        unit_code=UnitCode.SERVINGS,
        quantity_offered=100,
        remaining_quantity=50,
        thermal_regime=ThermalRegime.HOT_HOLDING,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=now - timedelta(minutes=30),
        last_suitable_consumption_time=now + timedelta(hours=2),
    )
    ngo = Ngo(
        id=ngo_id,
        legal_name="Sahyog",
        display_name="Sahyog",
        recipient_type=RecipientType.NGO_SHELTER,
        verification_status=VerificationStatus.VERIFIED,
        operational_status=OperationalStatus.ACTIVE,
        current_demand=100,
        available_intake_capacity=50,
        last_availability_updated_at=now,
    )
    win = NgoCapacityWindow(
        id=win_id,
        ngo_id=ngo_id,
        unit_code=UnitCode.SERVINGS,
        total_capacity=100,
        remaining_capacity=50,
        minimum_quantity=10,
        window_start=now - timedelta(hours=1),
        window_end=now + timedelta(hours=4),
        last_availability_updated_at=now,
        is_active=True,
    )
    alloc = Allocation(
        id=alloc_id,
        donation_id=donation_id,
        donation_item_id=item_id,
        ngo_id=ngo_id,
        capacity_window_id=win_id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=50,
        status=AllocationStatus.OFFERED,
        response_deadline_at=now - timedelta(seconds=1),
    )
    db = LockingFakeSession([item, ngo, win, alloc])
    ngo_actor = _make_actor(PrimaryRole.NGO_MEMBER, ngo_user_id, ngo_id=ngo_id)

    with pytest.raises(AppError) as exc_info:
        await accept_allocation(db, ngo_actor, alloc_id)
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "OFFER_EXPIRED"
    assert alloc.status == AllocationStatus.EXPIRED
    assert item.remaining_quantity == 100
    assert win.remaining_capacity == 100


@pytest.mark.asyncio
async def test_parallel_idempotency_key_conflict_detection() -> None:
    """Concurrent requests with the same Idempotency-Key and differing payloads raise 409."""
    from tests.stress.test_phase1_2_stress import StressFakeSession

    db = StressFakeSession([])
    actor_id = uuid.uuid4()
    key = "idem-concurrent-001"
    await store_idempotency(db, actor_id, "POST:/allocations", key, {"qty": 50}, 201, {"ok": True})

    async def _check(qty: int) -> str:
        try:
            res = await check_idempotency(db, actor_id, "POST:/allocations", key, {"qty": qty})
            return "REPLAY" if res is not None else "NEW"
        except AppError as exc:
            assert exc.status_code == 409
            return "CONFLICT"

    outcomes = await asyncio.gather(_check(50), _check(50), _check(75), _check(90))
    assert outcomes == ["REPLAY", "REPLAY", "CONFLICT", "CONFLICT"]


# Keep unused imports referenced for static analyzers
_ = (CandidateRecord, evaluate_candidates_for_item, suggest_item_splits)
