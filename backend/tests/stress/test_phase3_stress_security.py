"""Exhaustive stress, property, concurrency, and security tests for Phase 3."""

from __future__ import annotations

import asyncio
import random
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.idempotency import check_idempotency, store_idempotency
from app.core.security import AuthenticatedActor
from app.integrations.geo import RouteEstimate, RouteMatrixService
from app.models.core import (
    Allocation,
    CustodyCheckpoint,
    DistributionReport,
    Donation,
    DonationItem,
    IdempotencyKey,
    Location,
    Ngo,
    NgoCapacityWindow,
)
from app.models.enums import (
    AccountStatus,
    AllocationStatus,
    ContaminationStatus,
    CustodyStage,
    DonationStatus,
    EligibilityStatus,
    OperationalStatus,
    PrimaryRole,
    ReadingSource,
    RecipientType,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)
from app.schemas.donations import (
    AllocationCreateRequest,
    AllocationSplitItemRequest,
    CustodyCheckpointCreateRequest,
    DistributionReportCreateRequest,
    HandoverVerifyRequest,
)
from app.services.allocation import (
    accept_allocation,
    cancel_allocation,
    create_allocations,
    enforce_lazy_expiry,
    hash_handover_pin,
    propose_amendment,
    reject_allocation,
)
from app.services.custody import (
    record_custody_checkpoint,
    submit_distribution_report,
    verify_handover_pin,
)
from app.services.eligibility import evaluate_item_eligibility, safety_buffer_for_regime
from app.services.matching import (
    CandidateRecord,
    SplitCandidateInput,
    evaluate_candidates_for_item,
    suggest_item_splits,
)
from sqlalchemy.ext.asyncio import AsyncSession

NOW = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)
TEST_SETTINGS = Settings(
    app_env="test",
    handover_pin_hmac_secret="phase3-stress-test-hmac-secret-key-32",
)


class _FixedRouteService(RouteMatrixService):
    """Deterministic route estimator for stress tests."""

    def __init__(self, duration_min: int = 12, distance_km: float = 3.0) -> None:
        self._duration_min = duration_min
        self._distance_km = distance_km

    async def estimate_batch(
        self,
        origin: tuple[float, float],
        destinations: list[tuple[float, float]],
        vehicle_mode: str = "DRIVE",
    ) -> list[RouteEstimate]:
        return [
            RouteEstimate(
                distance_km=self._distance_km,
                duration_min=self._duration_min,
                eta_source="HAVERSINE_FALLBACK",
            )
            for _ in destinations
        ]


class Phase3FakeSession:
    """In-memory async session stub with SQL capture and async row-lock serialization."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records
        self.executed_sql: list[str] = []
        self._lock = asyncio.Lock()

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if isinstance(obj, Allocation) and getattr(obj, "created_at", None) is None:
            obj.created_at = NOW
        self._records.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    def _compile_sql(self, stmt: Any) -> str:
        sql = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        self.executed_sql.append(sql)
        return sql

    async def scalar(self, stmt: Any) -> Any:
        async with self._lock:
            res = await self._scalars_unlocked(stmt)
            items = res.all()
            return items[0] if items else None

    async def scalars(self, stmt: Any) -> Any:
        async with self._lock:
            return await self._scalars_unlocked(stmt)

    async def _scalars_unlocked(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_raw = self._compile_sql(stmt)
        sql_norm = sql_raw.replace("-", "")

        matched: list[Any] = []
        for rec in self._records:
            if not isinstance(rec, entity):
                continue
            if entity is Donation and rec.id.hex in sql_norm:
                matched.append(rec)
            elif entity is DonationItem:
                if rec.id.hex in sql_norm or rec.donation_id.hex in sql_norm:
                    matched.append(rec)
            elif entity is Ngo and rec.id.hex in sql_norm:
                matched.append(rec)
            elif entity is NgoCapacityWindow:
                if rec.id.hex in sql_norm or rec.ngo_id.hex in sql_norm:
                    matched.append(rec)
            elif entity is Allocation and rec.id.hex in sql_norm:
                matched.append(rec)
            elif entity is CustodyCheckpoint and rec.allocation_id.hex in sql_norm:
                matched.append(rec)
            elif entity is DistributionReport and rec.allocation_id.hex in sql_norm:
                matched.append(rec)
            elif entity is IdempotencyKey and (
                rec.actor_id.hex in sql_norm
                and rec.route_key in sql_raw
                and rec.idempotency_key in sql_raw
            ):
                matched.append(rec)

        if entity is DonationItem:
            matched.sort(key=lambda r: r.id)
        elif entity is NgoCapacityWindow:
            matched.sort(key=lambda r: (r.ngo_id, r.id))
        elif entity is Ngo:
            matched.sort(key=lambda r: r.id)
        elif entity is CustodyCheckpoint:
            matched.sort(key=lambda r: r.recorded_at)

        class _Result:
            def __init__(self, rows: list[Any]) -> None:
                self._rows = rows

            def all(self) -> list[Any]:
                return self._rows

            def __iter__(self) -> Any:
                return iter(self._rows)

        return _Result(matched)


@pytest.mark.parametrize("case_idx", range(125))
def test_randomized_fssai_eligibility_125_cases(case_idx: int) -> None:
    """120 randomized FSSAI temperature/time-window/regime combinations obey safety invariants."""
    rng = random.Random(3000 + case_idx)
    regime = rng.choice(list(ThermalRegime))
    temp_c = rng.choice([None, round(rng.uniform(-25.0, 85.0), 1)])
    contam = rng.choice(list(ContaminationStatus))
    prep_offset_min = rng.randint(10, 300)
    expiry_offset_min = rng.randint(-30, 360)
    is_pre_packed = rng.choice([False, True])
    food_category = rng.choice(["PREPARED_MEAL", "DRY_RATION", "DAIRY", "BAKERY_PACKED"])

    prepared_at = NOW - timedelta(minutes=prep_offset_min)
    expiry_at = NOW + timedelta(minutes=expiry_offset_min)

    res = evaluate_item_eligibility(
        thermal_regime=regime,
        temp_at_submission_c=temp_c,
        contamination_status=contam,
        prepared_at=prepared_at,
        last_suitable_consumption_time=expiry_at,
        is_pre_packed=is_pre_packed,
        fssai_license_no="12224026000123" if is_pre_packed else None,
        batch_lot_no="LOT-99" if is_pre_packed else None,
        food_category=food_category,
        now=NOW,
    )

    if expiry_offset_min <= 0:
        assert res.status == EligibilityStatus.EXPIRED
    elif contam == ContaminationStatus.SUSPECTED:
        assert res.status == EligibilityStatus.INELIGIBLE
    elif regime == ThermalRegime.HOT_HOLDING and prep_offset_min >= 240:
        assert res.status == EligibilityStatus.EXPIRED
    elif (
        temp_c is not None
        and regime in {ThermalRegime.HOT_HOLDING, ThermalRegime.CHILLED}
        and 5.0 <= temp_c <= 60.0
    ):
        assert res.status == EligibilityStatus.INELIGIBLE
        assert "TEMPERATURE_DANGER_ZONE" in res.reason_codes
    elif regime == ThermalRegime.FROZEN and temp_c is not None and temp_c > -18.0:
        assert res.status == EligibilityStatus.INELIGIBLE


@pytest.mark.asyncio
@pytest.mark.parametrize("case_idx", range(125))
async def test_randomized_t_total_and_split_solver_conservation_125_cases(case_idx: int) -> None:
    """120 randomized T_total + split-solver combinations preserve quantity & minimum bounds."""
    rng = random.Random(6000 + case_idx)
    regime = rng.choice(list(ThermalRegime))
    unit = rng.choice(list(UnitCode))
    item_qty = rng.randint(20, 250)
    minutes_until_expiry = rng.randint(20, 300)
    travel_min = rng.randint(5, 60)
    buffer_min = safety_buffer_for_regime(regime)

    item = DonationItem(
        id=uuid.uuid4(),
        donation_id=uuid.uuid4(),
        name=f"Batch-{case_idx}",
        food_category="DRY_RATION" if regime == ThermalRegime.AMBIENT else "PREPARED_MEAL",
        dietary_type="VEG",
        allergen_tags=[],
        is_pre_packed=False,
        unit_code=unit,
        quantity_offered=item_qty,
        remaining_quantity=item_qty,
        thermal_regime=regime,
        temp_at_submission_c=70.0 if regime == ThermalRegime.HOT_HOLDING else 2.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=NOW - timedelta(minutes=20),
        last_suitable_consumption_time=NOW + timedelta(minutes=minutes_until_expiry),
    )
    donor_loc = Location(
        id=uuid.uuid4(),
        label="Donor",
        address_line_1="10 MI Road",
        locality="MI Road",
        city="Jaipur",
        postal_code="302001",
        latitude=26.9124,
        longitude=75.7873,
    )

    records: list[CandidateRecord] = []
    for i in range(rng.randint(2, 6)):
        ngo_id = uuid.uuid4()
        loc_id = uuid.uuid4()
        cap = rng.randint(10, 120)
        min_q = rng.randint(5, min(40, cap))
        cand_unit = unit if i < 2 or rng.random() > 0.25 else UnitCode.KG
        ngo = Ngo(
            id=ngo_id,
            display_name=f"Org-{i}",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            max_service_radius_km=25.0,
            collection_capability="VAN",
            storage_capability={"hot_holding": True, "cold_storage": True, "frozen_storage": True},
            food_categories_accepted=["ALL"],
            capabilities={"reliability_prior": 0.85},
            available_intake_capacity=cap,
            last_availability_updated_at=NOW - timedelta(minutes=10),
        )
        loc = Location(
            id=loc_id,
            label=f"Loc-{i}",
            address_line_1="20 Station Rd",
            locality="Bani Park",
            city="Jaipur",
            postal_code="302016",
            latitude=26.92 + 0.001 * i,
            longitude=75.79 + 0.001 * i,
        )
        win = NgoCapacityWindow(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            unit_code=cand_unit,
            current_demand=cap,
            total_capacity=cap,
            remaining_capacity=cap,
            minimum_quantity=min_q,
            partial_acceptance_allowed=True,
            window_start=NOW - timedelta(hours=1),
            window_end=NOW + timedelta(hours=6),
            is_active=True,
            last_availability_updated_at=NOW - timedelta(minutes=10),
        )
        records.append(CandidateRecord(ngo=ngo, location=loc, window=win))

    route_svc = _FixedRouteService(duration_min=travel_min, distance_km=3.0)
    candidates = await evaluate_candidates_for_item(
        item=item,
        donor_location=donor_loc,
        records=records,
        route_service=route_svc,
        now=NOW,
    )

    expected_t_total = 10 + 15 + travel_min + 10
    expected_time_ok = (expected_t_total + buffer_min) <= minutes_until_expiry
    for cand in candidates:
        assert cand.t_total_min == expected_t_total
        assert cand.time_feasible is expected_time_ok
        if not expected_time_ok:
            assert cand.eligible is False
            assert cand.score == 0.0
            assert "TIME_INFEASIBLE" in cand.exclusion_reasons

    eligible_inputs = [
        SplitCandidateInput(
            ngo_id=c.ngo_id,
            capacity_window_id=c.capacity_window_id or uuid.uuid4(),
            display_name=c.display_name,
            unit_code=c.unit_code or unit,
            remaining_capacity=c.available_intake_capacity,
            minimum_quantity=c.minimum_quantity,
            partial_acceptance_allowed=c.partial_acceptance_allowed,
            score=c.score,
        )
        for c in candidates
        if c.eligible
    ]
    splits = suggest_item_splits(
        donation_item_id=item.id,
        item_remaining_qty=item.remaining_quantity,
        candidates=eligible_inputs,
    )
    total_allocated = sum(s.suggested_quantity for s in splits)
    assert total_allocated <= item.remaining_quantity
    by_ngo = {c.ngo_id: c for c in eligible_inputs}
    for s in splits:
        assert s.unit_code == unit
        assert s.suggested_quantity >= by_ngo[s.ngo_id].minimum_quantity
        assert s.suggested_quantity <= by_ngo[s.ngo_id].remaining_capacity


def _build_allocation_fixture(
    *,
    donor_id: uuid.UUID | None = None,
    ngo_ids: list[uuid.UUID] | None = None,
    item_qty: int = 100,
    ngo_cap: int = 80,
) -> tuple[
    Phase3FakeSession,
    Donation,
    list[DonationItem],
    list[Ngo],
    list[NgoCapacityWindow],
    AuthenticatedActor,
    list[AuthenticatedActor],
]:
    d_id = donor_id or uuid.uuid4()
    n_ids = ngo_ids or [uuid.uuid4(), uuid.uuid4()]
    donation = Donation(
        id=uuid.uuid4(),
        reference_code="RF-STRESS-001",
        donor_user_id=d_id,
        location_id=uuid.uuid4(),
        status=DonationStatus.MATCHABLE,
        pickup_responsibility="NGO_OWN",
        donor_safety_confirmed=True,
        good_samaritan_ack=True,
        pickup_ready_from=NOW,
        pickup_deadline_at=NOW + timedelta(hours=3),
    )
    item1 = DonationItem(
        id=uuid.UUID("00000000-0000-0000-0000-000000000010"),
        donation_id=donation.id,
        name="Hot Khichdi",
        food_category="PREPARED_MEAL",
        dietary_type="VEG",
        allergen_tags=[],
        is_pre_packed=False,
        unit_code=UnitCode.SERVINGS,
        quantity_offered=item_qty,
        remaining_quantity=item_qty,
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=72.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=NOW - timedelta(minutes=20),
        last_suitable_consumption_time=NOW + timedelta(hours=3),
    )
    item2 = DonationItem(
        id=uuid.UUID("00000000-0000-0000-0000-000000000020"),
        donation_id=donation.id,
        name="Fresh Roti",
        food_category="PREPARED_MEAL",
        dietary_type="VEG",
        allergen_tags=[],
        is_pre_packed=False,
        unit_code=UnitCode.SERVINGS,
        quantity_offered=item_qty,
        remaining_quantity=item_qty,
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=70.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=NOW - timedelta(minutes=20),
        last_suitable_consumption_time=NOW + timedelta(hours=3),
    )

    ngos: list[Ngo] = []
    windows: list[NgoCapacityWindow] = []
    ngo_actors: list[AuthenticatedActor] = []
    for idx, nid in enumerate(n_ids):
        ngo = Ngo(
            id=nid,
            display_name=f"NGO-{idx}",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            max_service_radius_km=20.0,
            collection_capability="VAN",
            storage_capability={"hot_holding": True, "cold_storage": True},
            food_categories_accepted=["ALL"],
            capabilities={},
            available_intake_capacity=ngo_cap,
            last_availability_updated_at=NOW - timedelta(minutes=5),
        )
        win = NgoCapacityWindow(
            id=uuid.uuid4(),
            ngo_id=nid,
            unit_code=UnitCode.SERVINGS,
            current_demand=ngo_cap,
            total_capacity=ngo_cap,
            remaining_capacity=ngo_cap,
            minimum_quantity=10,
            partial_acceptance_allowed=True,
            window_start=NOW - timedelta(hours=1),
            window_end=NOW + timedelta(hours=5),
            is_active=True,
            last_availability_updated_at=NOW - timedelta(minutes=5),
        )
        ngos.append(ngo)
        windows.append(win)
        ngo_actors.append(
            AuthenticatedActor(
                user_id=uuid.uuid4(),
                display_name=f"NGO Member {idx}",
                email=f"ngo{idx}@mealonwheel.test",
                primary_role=PrimaryRole.NGO_MEMBER,
                account_status=AccountStatus.ACTIVE,
                ngo_id=nid,
            )
        )

    donor_actor = AuthenticatedActor(
        user_id=d_id,
        display_name="Demo Donor",
        email="donor@mealonwheel.test",
        primary_role=PrimaryRole.DONOR,
        account_status=AccountStatus.ACTIVE,
    )
    records: list[Any] = [donation, item1, item2, *ngos, *windows]
    return (
        Phase3FakeSession(records),
        donation,
        [item1, item2],
        ngos,
        windows,
        donor_actor,
        ngo_actors,
    )


@pytest.mark.asyncio
async def test_deterministic_lock_ordering_under_reversed_caller_inputs() -> None:
    """Locks on donation_items and ngo_capacity_windows are acquired in ascending ID order."""
    ngo_a = uuid.UUID("00000000-0000-0000-0000-0000000000a1")
    ngo_b = uuid.UUID("00000000-0000-0000-0000-0000000000b2")
    db, donation, items, _ngos, windows, donor_actor, _ngo_actors = _build_allocation_fixture(
        ngo_ids=[ngo_b, ngo_a]
    )

    # Caller submits item2 before item1 and ngo_b before ngo_a
    req = AllocationCreateRequest(
        splits=[
            AllocationSplitItemRequest(
                donation_item_id=items[1].id,
                ngo_id=ngo_b,
                capacity_window_id=windows[0].id,
                unit_code=UnitCode.SERVINGS,
                allocated_quantity=20,
            ),
            AllocationSplitItemRequest(
                donation_item_id=items[0].id,
                ngo_id=ngo_a,
                capacity_window_id=windows[1].id,
                unit_code=UnitCode.SERVINGS,
                allocated_quantity=25,
            ),
        ]
    )
    allocs, pins = await create_allocations(
        cast(AsyncSession, db), donor_actor, donation.id, req, settings=TEST_SETTINGS
    )
    assert len(allocs) == 2
    assert len(pins) == 2

    item_lock_sql = [s for s in db.executed_sql if "FROM donation_items" in s and "FOR UPDATE" in s]
    win_lock_sql = [
        s for s in db.executed_sql if "FROM ngo_capacity_windows" in s and "FOR UPDATE" in s
    ]
    assert item_lock_sql, "Expected SELECT ... FOR UPDATE on donation_items"
    assert win_lock_sql, "Expected SELECT ... FOR UPDATE on ngo_capacity_windows"
    assert "ORDER BY donation_items.id ASC" in item_lock_sql[0]
    assert (
        "ORDER BY ngo_capacity_windows.ngo_id ASC, ngo_capacity_windows.id ASC" in win_lock_sql[0]
    )


@pytest.mark.asyncio
async def test_concurrent_allocation_and_accept_cancel_expire_races() -> None:
    """Concurrent asyncio.gather races prevent oversell and double-accept/cancel."""
    db, donation, items, _ngos, windows, donor_actor, ngo_actors = _build_allocation_fixture(
        item_qty=50, ngo_cap=100
    )

    async def _try_alloc(qty: int) -> str:
        try:
            req = AllocationCreateRequest(
                splits=[
                    AllocationSplitItemRequest(
                        donation_item_id=items[0].id,
                        ngo_id=ngo_actors[0].ngo_id or uuid.uuid4(),
                        capacity_window_id=windows[0].id,
                        unit_code=UnitCode.SERVINGS,
                        allocated_quantity=qty,
                    )
                ]
            )
            await create_allocations(
                cast(AsyncSession, db), donor_actor, donation.id, req, settings=TEST_SETTINGS
            )
            return "OK"
        except AppError as exc:
            return exc.code

    # Two concurrent 35-serving allocations on a 50-serving item: one succeeds, one fails
    results = await asyncio.gather(_try_alloc(35), _try_alloc(35))
    assert sorted(results) == ["ALLOCATION_QUANTITY_EXCEEDED", "OK"]
    assert items[0].remaining_quantity == 15

    # Grab the created allocation and race accept vs cancel
    alloc = next(r for r in db._records if isinstance(r, Allocation))

    async def _try_accept() -> str:
        try:
            await accept_allocation(cast(AsyncSession, db), ngo_actors[0], alloc.id)
            return "ACCEPTED"
        except AppError as exc:
            return exc.code

    async def _try_cancel() -> str:
        try:
            await cancel_allocation(
                cast(AsyncSession, db), donor_actor, alloc.id, reason_code="RACE_TEST"
            )
            return "CANCELLED"
        except AppError as exc:
            return exc.code

    race_res = await asyncio.gather(_try_accept(), _try_cancel())
    assert len(race_res) == 2
    assert alloc.status in {AllocationStatus.ACCEPTED, AllocationStatus.CANCELLED}

    # Test lazy expiry blocks late accept
    expired_alloc = Allocation(
        id=uuid.uuid4(),
        donation_id=donation.id,
        donation_item_id=items[0].id,
        ngo_id=ngo_actors[1].ngo_id or uuid.uuid4(),
        capacity_window_id=windows[1].id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=15,
        status=AllocationStatus.OFFERED,
        t_dispatch_min=10,
        t_pickup_min=15,
        t_travel_min=15,
        t_handover_min=10,
        t_total_min=50,
        safety_buffer_min=25,
        time_feasible=True,
        handover_pin_hash=hash_handover_pin("123456", TEST_SETTINGS.handover_pin_hmac_secret),
        response_deadline_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    items[0].remaining_quantity = 0
    db.add(expired_alloc)

    with pytest.raises(AppError) as exc_info:
        await accept_allocation(cast(AsyncSession, db), ngo_actors[1], expired_alloc.id)
    assert exc_info.value.code == "OFFER_EXPIRED"
    assert expired_alloc.status == AllocationStatus.EXPIRED
    assert items[0].remaining_quantity == 15


@pytest.mark.parametrize("attempt_idx", range(50))
@pytest.mark.asyncio
async def test_bruteforce_wrong_handover_pin_rejected(attempt_idx: int) -> None:
    """50 wrong 6-digit handover PINs are rejected with 403 without mutating allocation state."""
    db, donation, items, _ngos, windows, _donor_actor, ngo_actors = _build_allocation_fixture()
    correct_pin = "849201"
    wrong_pin = f"{(attempt_idx * 19381 + 100001) % 1_000_000:06d}"
    if wrong_pin == correct_pin:
        wrong_pin = "000000"

    alloc = Allocation(
        id=uuid.uuid4(),
        donation_id=donation.id,
        donation_item_id=items[0].id,
        ngo_id=ngo_actors[0].ngo_id or uuid.uuid4(),
        capacity_window_id=windows[0].id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=20,
        status=AllocationStatus.ACCEPTED,
        pickup_owner_id=ngo_actors[0].user_id,
        t_dispatch_min=10,
        t_pickup_min=15,
        t_travel_min=15,
        t_handover_min=10,
        t_total_min=50,
        safety_buffer_min=25,
        time_feasible=True,
        handover_pin_hash=hash_handover_pin(correct_pin, TEST_SETTINGS.handover_pin_hmac_secret),
        response_deadline_at=NOW + timedelta(hours=1),
    )
    db.add(alloc)

    with pytest.raises(AppError) as exc_info:
        await verify_handover_pin(
            cast(AsyncSession, db),
            ngo_actors[0],
            alloc.id,
            HandoverVerifyRequest(
                handover_pin=wrong_pin,
                temperature_c=68.0,
                reading_source=ReadingSource.MANUAL_PROBE,
            ),
            settings=TEST_SETTINGS,
        )
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "INVALID_HANDOVER_PIN"
    assert alloc.status == AllocationStatus.ACCEPTED


@pytest.mark.asyncio
async def test_rbac_donor_and_cross_ngo_forbidden_403() -> None:
    """Donor cannot accept/reject own offer; NGO A cannot act on NGO B's allocation."""
    db, donation, items, _ngos, windows, donor_actor, ngo_actors = _build_allocation_fixture()
    ngo_a = ngo_actors[0]
    ngo_b = ngo_actors[1]

    alloc_b = Allocation(
        id=uuid.uuid4(),
        donation_id=donation.id,
        donation_item_id=items[0].id,
        ngo_id=ngo_b.ngo_id or uuid.uuid4(),
        capacity_window_id=windows[1].id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=25,
        status=AllocationStatus.OFFERED,
        t_dispatch_min=10,
        t_pickup_min=15,
        t_travel_min=15,
        t_handover_min=10,
        t_total_min=50,
        safety_buffer_min=25,
        time_feasible=True,
        handover_pin_hash=hash_handover_pin("112233", TEST_SETTINGS.handover_pin_hmac_secret),
        response_deadline_at=NOW + timedelta(hours=1),
    )
    db.add(alloc_b)

    # Donor attempting to accept/reject own offer -> 403
    donor_actions: list[Callable[[], Awaitable[Any]]] = [
        lambda: accept_allocation(cast(AsyncSession, db), donor_actor, alloc_b.id),
        lambda: reject_allocation(
            cast(AsyncSession, db), donor_actor, alloc_b.id, reason_code="NO"
        ),
        lambda: propose_amendment(
            cast(AsyncSession, db), donor_actor, alloc_b.id, amended_quantity=15
        ),
    ]
    for fn in donor_actions:
        with pytest.raises(AppError) as exc_info:
            await fn()
        assert exc_info.value.status_code == 403

    # NGO A attempting to accept/reject/amend/handover/custody/report on NGO B's allocation -> 403
    ngo_a_actions: list[Callable[[], Awaitable[Any]]] = [
        lambda: accept_allocation(cast(AsyncSession, db), ngo_a, alloc_b.id),
        lambda: reject_allocation(cast(AsyncSession, db), ngo_a, alloc_b.id, reason_code="NO"),
        lambda: propose_amendment(cast(AsyncSession, db), ngo_a, alloc_b.id, amended_quantity=15),
        lambda: record_custody_checkpoint(
            cast(AsyncSession, db),
            ngo_a,
            alloc_b.id,
            CustodyCheckpointCreateRequest(
                stage=CustodyStage.TRANSPORT,
                temperature_c=66.0,
                reading_source=ReadingSource.LOGGER,
            ),
        ),
        lambda: submit_distribution_report(
            cast(AsyncSession, db),
            ngo_a,
            alloc_b.id,
            DistributionReportCreateRequest(
                distributed_quantity=10,
                unaccounted_quantity=0,
                distribution_location="Shelter A",
                distributed_at=NOW,
            ),
        ),
    ]
    for fn in ngo_a_actions:
        with pytest.raises(AppError) as exc_info:
            await fn()
        assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_idempotency_key_conflict_409() -> None:
    """Reusing an Idempotency-Key with a different payload raises 409 IDEMPOTENCY_CONFLICT."""
    session = cast(AsyncSession, Phase3FakeSession([]))
    actor_id = uuid.uuid4()
    route_key = "POST:/api/v1/donations/123/allocations"
    idem_key = "idem-phase3-001"
    payload_a = {"splits": [{"ngo_id": "a", "allocated_quantity": 30}]}
    payload_b = {"splits": [{"ngo_id": "a", "allocated_quantity": 40}]}

    cached = await check_idempotency(session, actor_id, route_key, idem_key, payload_a)
    assert cached is None
    await store_idempotency(
        session,
        actor_id,
        route_key,
        idem_key,
        payload_a,
        response_status=201,
        response_body={"created": 1},
    )

    replay = await check_idempotency(session, actor_id, route_key, idem_key, payload_a)
    assert replay is not None
    assert replay == (201, {"created": 1})

    with pytest.raises(AppError) as exc_info:
        await check_idempotency(session, actor_id, route_key, idem_key, payload_b)
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "IDEMPOTENCY_CONFLICT"


@pytest.mark.asyncio
async def test_spoiled_and_disposed_never_return_to_matchable_pool() -> None:
    """SPOILED_IN_TRANSIT and DISPOSED allocations cannot release qty or take new checkpoints."""
    db, donation, items, _ngos, windows, _donor_actor, ngo_actors = _build_allocation_fixture(
        item_qty=100, ngo_cap=100
    )
    items[0].remaining_quantity = 70
    windows[0].remaining_capacity = 70
    alloc = Allocation(
        id=uuid.uuid4(),
        donation_id=donation.id,
        donation_item_id=items[0].id,
        ngo_id=ngo_actors[0].ngo_id or uuid.uuid4(),
        capacity_window_id=windows[0].id,
        unit_code=UnitCode.SERVINGS,
        allocated_quantity=30,
        received_quantity=30,
        status=AllocationStatus.IN_TRANSIT,
        pickup_owner_id=ngo_actors[0].user_id,
        t_dispatch_min=10,
        t_pickup_min=15,
        t_travel_min=15,
        t_handover_min=10,
        t_total_min=50,
        safety_buffer_min=25,
        time_feasible=True,
        handover_pin_hash=hash_handover_pin("555555", TEST_SETTINGS.handover_pin_hmac_secret),
        response_deadline_at=NOW + timedelta(hours=1),
    )
    db.add(alloc)

    session = cast(AsyncSession, db)
    # Trigger danger-zone excursion -> SPOILED_IN_TRANSIT
    await record_custody_checkpoint(
        session,
        ngo_actors[0],
        alloc.id,
        CustodyCheckpointCreateRequest(
            stage=CustodyStage.TRANSPORT,
            temperature_c=42.0,
            reading_source=ReadingSource.LOGGER,
        ),
    )
    assert alloc.status == AllocationStatus.SPOILED_IN_TRANSIT
    assert items[0].remaining_quantity == 70
    assert windows[0].remaining_capacity == 70

    # Further custody checkpoints blocked
    with pytest.raises(AppError) as exc_info:
        await record_custody_checkpoint(
            session,
            ngo_actors[0],
            alloc.id,
            CustodyCheckpointCreateRequest(
                stage=CustodyStage.HANDOVER,
                temperature_c=68.0,
                reading_source=ReadingSource.MANUAL_PROBE,
            ),
        )
    assert exc_info.value.status_code == 409

    # Disposal report transitions to DISPOSED without returning quantity to pool
    await submit_distribution_report(
        session,
        ngo_actors[0],
        alloc.id,
        DistributionReportCreateRequest(
            distributed_quantity=0,
            unaccounted_quantity=30,
            disposition_code="DISPOSED_ON_SITE",
            distribution_location="Bio-waste facility",
            distributed_at=NOW,
        ),
    )
    assert alloc.status.value == AllocationStatus.DISPOSED.value
    assert items[0].remaining_quantity == 70
    assert windows[0].remaining_capacity == 70
    assert await enforce_lazy_expiry(session, alloc, now=NOW + timedelta(hours=5)) is False
