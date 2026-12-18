"""EN2-47 8-Benchmark Acceptance Suite against the Jaipur Synthetic Dataset.

Verifies all 8 practical benchmarks defined in 16_TEST_PLAN_AND_ACCEPTANCE.md:
1. Hyperlocal accuracy
2. Time-window feasibility (T_total hard filter)
3. Recipient verification (NGO_SHELTER + COMMUNITY_FRIDGE)
4. Live capacity & freshness
5. Multi-recipient split allocation (hot + chilled without oversell)
6. 5-stage temperature traceability (MANUAL_PROBE, LOGGER, UNAVAILABLE + excursion)
7. Failure recovery (rejection -> pool release -> backup reallocation)
8. End-to-end donor-visible proof & stage-gated privacy
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor
from app.integrations.geo import RouteMatrixService
from app.models.core import (
    Allocation,
    CustodyCheckpoint,
    Donation,
    DonationItem,
    Location,
    Ngo,
    NgoCapacityWindow,
)
from app.models.enums import (
    AccountStatus,
    AllocationStatus,
    CustodyStage,
    MembershipStatus,
    PrimaryRole,
    ReadingSource,
    RecipientType,
    UnitCode,
)
from app.schemas.donations import (
    AllocationCreateRequest,
    AllocationSplitItemRequest,
    CustodyCheckpointCreateRequest,
    DistributionReportCreateRequest,
    HandoverVerifyRequest,
)
from app.scripts.seed_synthetic import SEED_IDS, build_synthetic_seed_bundle
from app.services.allocation import (
    accept_allocation,
    create_allocations,
    reject_allocation,
    to_stage_gated_dto,
)
from app.services.custody import (
    record_custody_checkpoint,
    submit_distribution_report,
    verify_handover_pin,
)
from app.services.matching import (
    CandidateRecord,
    SplitCandidateInput,
    evaluate_candidates_for_item,
    suggest_item_splits,
)


class BenchmarkFakeSession:
    """In-memory transactional session stub for EN2-47 end-to-end benchmark suite."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "recorded_at", None) is None and isinstance(obj, CustodyCheckpoint):
            obj.recorded_at = datetime.now(UTC)
        if getattr(obj, "created_at", None) is None and hasattr(obj, "created_at"):
            obj.created_at = datetime.now(UTC)
        self._records.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    async def scalar(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_norm = str(stmt.compile(compile_kwargs={"literal_binds": True})).replace("-", "")
        for rec in self._records:
            if isinstance(rec, entity):
                if entity is Donation and rec.id.hex in sql_norm:
                    return rec
                if entity is DonationItem and rec.id.hex in sql_norm:
                    return rec
                if entity is Ngo and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoCapacityWindow and rec.id.hex in sql_norm:
                    return rec
                if entity is Allocation and rec.id.hex in sql_norm:
                    return rec
                if entity is Location and rec.id.hex in sql_norm:
                    return rec
        return None

    async def scalars(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_norm = str(stmt.compile(compile_kwargs={"literal_binds": True})).replace("-", "")
        items = [r for r in self._records if isinstance(r, entity)]
        if entity in (DonationItem, NgoCapacityWindow, CustodyCheckpoint):
            filtered = [r for r in items if r.id.hex in sql_norm]
            if not filtered and entity is CustodyCheckpoint:
                filtered = [r for r in items if r.allocation_id.hex in sql_norm]
            items = filtered

        class _Result:
            def all(self) -> list[Any]:
                return items

            def __iter__(self) -> Iterator[Any]:
                return iter(items)

        return _Result()


def _build_candidates_from_bundle(
    bundle: list[Any],
) -> tuple[Location, list[DonationItem], list[CandidateRecord]]:
    donor_loc = next(r for r in bundle if isinstance(r, Location) and r.id == SEED_IDS["donor_loc"])
    items = [r for r in bundle if isinstance(r, DonationItem)]
    locs_by_id = {r.id: r for r in bundle if isinstance(r, Location)}
    wins_by_ngo = {r.ngo_id: r for r in bundle if isinstance(r, NgoCapacityWindow)}
    ngos = [r for r in bundle if isinstance(r, Ngo)]
    candidates = [
        CandidateRecord(
            ngo=ngo,
            location=locs_by_id[ngo.location_id] if ngo.location_id else None,
            window=wins_by_ngo[ngo.id],
        )
        for ngo in ngos
    ]
    return donor_loc, items, candidates


def _actor(
    role: PrimaryRole, user_id: uuid.UUID, ngo_id: uuid.UUID | None = None
) -> AuthenticatedActor:
    return AuthenticatedActor(
        user_id=user_id,
        primary_role=role,
        account_status=AccountStatus.ACTIVE,
        display_name="Benchmark Actor",
        email="bench@mealonwheel.test",
        ngo_id=ngo_id,
        ngo_membership_status=MembershipStatus.ACTIVE if ngo_id else None,
        is_demo=True,
    )


@pytest.mark.asyncio
async def test_en2_47_all_8_benchmarks_end_to_end() -> None:
    """Prove all 8 EN2-47 acceptance benchmarks pass deterministically on the Jaipur dataset."""
    now = datetime.now(UTC)
    bundle = build_synthetic_seed_bundle(now=now)
    db = BenchmarkFakeSession(bundle)
    settings = Settings(app_env="test", demo_mode=True, routing_provider="haversine")
    route_svc = RouteMatrixService(settings)

    donor_loc, items, candidates = _build_candidates_from_bundle(bundle)
    rice = next(i for i in items if i.name == "Vegetable Rice")
    dessert = next(i for i in items if i.name == "Chilled Dessert Trays")

    # Tight safe window (90 min) so Jaipur Outer Highway Shelter fails T_total + 25m buffer
    rice.last_suitable_consumption_time = now + timedelta(minutes=90)

    # Benchmark 1 & 2: Hyperlocal accuracy + T_total hard filter
    rice_eval = await evaluate_candidates_for_item(
        item=rice,
        donor_location=donor_loc,
        records=candidates,
        route_service=route_svc,
        now=now,
    )
    eval_by_id = {c.ngo_id: c for c in rice_eval}

    # Benchmark 2: Outer shelter excluded strictly by TIME_INFEASIBLE
    outer_cand = eval_by_id[SEED_IDS["outer_ngo"]]
    assert outer_cand.eligible is False
    assert outer_cand.time_feasible is False
    assert "TIME_INFEASIBLE" in outer_cand.exclusion_reasons

    # Benchmark 3: Navjeevan Trust (PENDING) blocked by NGO_NOT_VERIFIED
    nav_cand = eval_by_id[SEED_IDS["navjeevan_ngo"]]
    assert nav_cand.eligible is False
    assert "NGO_NOT_VERIFIED" in nav_cand.exclusion_reasons

    # Benchmark 1 & 5: Community Fridge blocked on HOT_HOLDING; Asha blocked on no hot_holding
    assert "COMMUNITY_FRIDGE_NO_HOT_HOLDING" in eval_by_id[SEED_IDS["fridge_ngo"]].exclusion_reasons
    assert "NO_HOT_HOLDING_STORAGE" in eval_by_id[SEED_IDS["asha_ngo"]].exclusion_reasons

    # Eligible hot-meal shelters: Sahyog, Udaan, Seva, Karuna
    assert eval_by_id[SEED_IDS["sahyog_ngo"]].eligible is True
    assert eval_by_id[SEED_IDS["karuna_ngo"]].eligible is True

    # Chilled dessert check: Jaipur Central Community Fridge IS eligible!
    dessert_eval = await evaluate_candidates_for_item(
        item=dessert,
        donor_location=donor_loc,
        records=candidates,
        route_service=route_svc,
        now=now,
    )
    dessert_by_id = {c.ngo_id: c for c in dessert_eval}
    assert dessert_by_id[SEED_IDS["fridge_ngo"]].eligible is True
    assert dessert_by_id[SEED_IDS["fridge_ngo"]].recipient_type == RecipientType.COMMUNITY_FRIDGE

    # Benchmark 5: Bounded subset split solver allocates 150 rice without oversell
    rice_split_inputs = [
        SplitCandidateInput(
            ngo_id=c.ngo_id,
            capacity_window_id=c.capacity_window_id,
            display_name=c.display_name,
            unit_code=rice.unit_code,
            remaining_capacity=c.available_intake_capacity,
            minimum_quantity=c.minimum_quantity,
            partial_acceptance_allowed=True,
            score=c.score,
        )
        for c in rice_eval
        if c.eligible and c.capacity_window_id is not None
    ]
    splits = suggest_item_splits(
        donation_item_id=rice.id,
        item_remaining_qty=rice.remaining_quantity,
        candidates=rice_split_inputs,
    )
    assert sum(s.suggested_quantity for s in splits) == 150

    # Benchmark 3 negative test: cannot allocate to PENDING Navjeevan Trust
    donor_actor = _actor(PrimaryRole.DONOR, SEED_IDS["donor_user"])
    nav_win = next(c.window for c in candidates if c.ngo.id == SEED_IDS["navjeevan_ngo"])
    with pytest.raises(AppError) as unverified_exc:
        await create_allocations(
            db,
            donor_actor,
            SEED_IDS["demo_donation"],
            AllocationCreateRequest(
                splits=[
                    AllocationSplitItemRequest(
                        donation_item_id=rice.id,
                        ngo_id=SEED_IDS["navjeevan_ngo"],
                        capacity_window_id=nav_win.id,
                        unit_code=UnitCode.SERVINGS,
                        allocated_quantity=50,
                    )
                ]
            ),
            settings=settings,
        )
    assert unverified_exc.value.code == "NGO_NOT_VERIFIED"

    # Benchmark 4 & 5: Split across Sahyog (100), Seva (50) Rice, and Community Fridge (50) Dessert
    sahyog_win = next(c.window for c in candidates if c.ngo.id == SEED_IDS["sahyog_ngo"])
    seva_win = next(c.window for c in candidates if c.ngo.id == SEED_IDS["seva_ngo"])
    fridge_win = next(c.window for c in candidates if c.ngo.id == SEED_IDS["fridge_ngo"])
    karuna_win = next(c.window for c in candidates if c.ngo.id == SEED_IDS["karuna_ngo"])

    allocs, pins = await create_allocations(
        db,
        donor_actor,
        SEED_IDS["demo_donation"],
        AllocationCreateRequest(
            splits=[
                AllocationSplitItemRequest(
                    donation_item_id=rice.id,
                    ngo_id=SEED_IDS["sahyog_ngo"],
                    capacity_window_id=sahyog_win.id,
                    unit_code=UnitCode.SERVINGS,
                    allocated_quantity=100,
                ),
                AllocationSplitItemRequest(
                    donation_item_id=rice.id,
                    ngo_id=SEED_IDS["seva_ngo"],
                    capacity_window_id=seva_win.id,
                    unit_code=UnitCode.SERVINGS,
                    allocated_quantity=50,
                ),
                AllocationSplitItemRequest(
                    donation_item_id=dessert.id,
                    ngo_id=SEED_IDS["fridge_ngo"],
                    capacity_window_id=fridge_win.id,
                    unit_code=UnitCode.SERVINGS,
                    allocated_quantity=50,
                ),
            ]
        ),
        settings=settings,
    )
    assert len(allocs) == 3
    assert rice.remaining_quantity == 0
    assert dessert.remaining_quantity == 0
    assert sahyog_win.remaining_capacity == 20
    assert fridge_win.remaining_capacity == 10

    sahyog_alloc = allocs[0]
    sahyog_pin = pins[sahyog_alloc.id]
    seva_alloc = allocs[1]
    fridge_alloc = allocs[2]
    fridge_pin = pins[fridge_alloc.id]

    # Benchmark 8 (stage-gated privacy): before ACCEPTED, NGO sees coarse locality only
    seva_actor = _actor(PrimaryRole.NGO_MEMBER, SEED_IDS["seva_user"], ngo_id=SEED_IDS["seva_ngo"])
    pre_dto = to_stage_gated_dto(seva_alloc, item=rice, location=donor_loc)
    assert not hasattr(pre_dto, "exact_address")

    # Benchmark 7: Failure recovery - Seva rejects 50 -> pool release -> Karuna reallocation
    await reject_allocation(db, seva_actor, seva_alloc.id, reason_code="VEHICLE_BREAKDOWN")
    assert seva_alloc.status == AllocationStatus.REJECTED
    assert rice.remaining_quantity == 50
    assert seva_win.remaining_capacity == 70

    reallocated, _ = await create_allocations(
        db,
        donor_actor,
        SEED_IDS["demo_donation"],
        AllocationCreateRequest(
            splits=[
                AllocationSplitItemRequest(
                    donation_item_id=rice.id,
                    ngo_id=SEED_IDS["karuna_ngo"],
                    capacity_window_id=karuna_win.id,
                    unit_code=UnitCode.SERVINGS,
                    allocated_quantity=50,
                )
            ]
        ),
        settings=settings,
    )
    assert len(reallocated) == 1
    assert rice.remaining_quantity == 0

    # Benchmark 6 & 8: Sahyog accepts -> PIN handover -> 5-stage custody -> Distribution Report
    sahyog_actor = _actor(
        PrimaryRole.NGO_MEMBER, SEED_IDS["sahyog_user"], ngo_id=SEED_IDS["sahyog_ngo"]
    )
    await accept_allocation(db, sahyog_actor, sahyog_alloc.id)
    post_dto = to_stage_gated_dto(sahyog_alloc, item=rice, location=donor_loc)
    assert getattr(post_dto, "exact_address", None) == "14 Tonk Road, Sitapura"

    await verify_handover_pin(
        db,
        sahyog_actor,
        sahyog_alloc.id,
        HandoverVerifyRequest(
            handover_pin=sahyog_pin,
            temperature_c=68.0,
            reading_source=ReadingSource.MANUAL_PROBE,
        ),
        settings=settings,
    )
    await record_custody_checkpoint(
        db,
        sahyog_actor,
        sahyog_alloc.id,
        CustodyCheckpointCreateRequest(
            stage=CustodyStage.TRANSPORT,
            temperature_c=None,
            reading_source=ReadingSource.UNAVAILABLE,
            notes="Insulated cambro sealed during transit",
        ),
    )
    await record_custody_checkpoint(
        db,
        sahyog_actor,
        sahyog_alloc.id,
        CustodyCheckpointCreateRequest(
            stage=CustodyStage.HANDOVER,
            temperature_c=65.5,
            reading_source=ReadingSource.MANUAL_PROBE,
            received_quantity=100,
        ),
    )
    report = await submit_distribution_report(
        db,
        sahyog_actor,
        sahyog_alloc.id,
        DistributionReportCreateRequest(
            distributed_quantity=100,
            unaccounted_quantity=0,
            distribution_location="Malviya Nagar Shelter Hall",
            distributed_at=now,
        ),
    )
    assert report.distributed_quantity == 100
    assert sahyog_alloc.status == AllocationStatus.DISTRIBUTED_REPORTED

    # Benchmark 6 (Community Fridge < 7 C): 4.2 C handover then 8.5 C -> SPOILED_IN_TRANSIT
    fridge_actor = _actor(
        PrimaryRole.NGO_MEMBER, SEED_IDS["fridge_user"], ngo_id=SEED_IDS["fridge_ngo"]
    )
    await accept_allocation(db, fridge_actor, fridge_alloc.id)
    await verify_handover_pin(
        db,
        fridge_actor,
        fridge_alloc.id,
        HandoverVerifyRequest(
            handover_pin=fridge_pin,
            temperature_c=4.2,
            reading_source=ReadingSource.LOGGER,
        ),
        settings=settings,
    )
    excursion_cp = await record_custody_checkpoint(
        db,
        fridge_actor,
        fridge_alloc.id,
        CustodyCheckpointCreateRequest(
            stage=CustodyStage.TRANSPORT,
            temperature_c=8.5,
            reading_source=ReadingSource.LOGGER,
        ),
    )
    assert excursion_cp.stage == CustodyStage.TRANSPORT
    assert fridge_alloc.status == AllocationStatus.SPOILED_IN_TRANSIT
