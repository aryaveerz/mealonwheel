"""Unit tests for Phase 3 FSSAI/IFSA eligibility, matching hard filters, and split solver."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.integrations.geo import RouteEstimate, RouteMatrixService
from app.models.core import DonationItem, Location, Ngo, NgoCapacityWindow
from app.models.enums import (
    ContaminationStatus,
    CustodyStage,
    DonationStatus,
    EligibilityStatus,
    OperationalStatus,
    ReadingSource,
    RecipientType,
    TempMonitoringCapability,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)
from app.services.eligibility import (
    check_checkpoint_temperature,
    derive_donation_status,
    evaluate_item_eligibility,
    safety_buffer_for_regime,
)
from app.services.matching import (
    CandidateRecord,
    SplitCandidateInput,
    evaluate_candidates_for_item,
    suggest_item_splits,
)

NOW = datetime(2026, 12, 18, 12, 0, 0, tzinfo=UTC)


class _StubRouteService(RouteMatrixService):
    """Deterministic route estimator stub for unit-testing matching without network."""

    def __init__(self, estimates_by_coord: dict[tuple[float, float], RouteEstimate]) -> None:
        self._estimates_by_coord = estimates_by_coord

    async def estimate_batch(
        self,
        origin: tuple[float, float],
        destinations: list[tuple[float, float]],
        vehicle_mode: str = "DRIVE",
    ) -> list[RouteEstimate]:
        return [
            self._estimates_by_coord.get(
                dest,
                RouteEstimate(distance_km=4.0, duration_min=15, eta_source="HAVERSINE_FALLBACK"),
            )
            for dest in destinations
        ]


def _make_item(
    *,
    regime: ThermalRegime = ThermalRegime.HOT_HOLDING,
    unit_code: UnitCode = UnitCode.SERVINGS,
    remaining_qty: int = 100,
    food_category: str = "PREPARED_MEAL",
    allergen_tags: list[str] | None = None,
    minutes_until_expiry: int = 180,
) -> DonationItem:
    return DonationItem(
        id=uuid.uuid4(),
        donation_id=uuid.uuid4(),
        name="Hot Dal Tadka & Rice",
        food_category=food_category,
        dietary_type="VEG",
        allergen_tags=allergen_tags or [],
        is_pre_packed=False,
        unit_code=unit_code,
        quantity_offered=remaining_qty,
        remaining_quantity=remaining_qty,
        thermal_regime=regime,
        temp_at_submission_c=72.0 if regime == ThermalRegime.HOT_HOLDING else 3.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
        prepared_at=NOW - timedelta(minutes=30),
        last_suitable_consumption_time=NOW + timedelta(minutes=minutes_until_expiry),
    )


def _make_donor_location() -> Location:
    return Location(
        id=uuid.uuid4(),
        label="Donor Kitchen",
        address_line_1="14 MI Road",
        locality="MI Road",
        city="Jaipur",
        postal_code="302001",
        latitude=26.9124,
        longitude=75.7873,
    )


def _make_candidate(
    *,
    name: str = "Sahyog Shelter",
    recipient_type: RecipientType = RecipientType.NGO_SHELTER,
    verification_status: VerificationStatus = VerificationStatus.VERIFIED,
    operational_status: OperationalStatus = OperationalStatus.ACTIVE,
    storage_capability: dict[str, Any] | None = None,
    food_categories_accepted: list[str] | None = None,
    allergen_exclusions: list[str] | None = None,
    max_service_radius_km: float = 15.0,
    unit_code: UnitCode = UnitCode.SERVINGS,
    remaining_capacity: int = 80,
    minimum_quantity: int = 20,
    partial_acceptance_allowed: bool = True,
    window_is_active: bool = True,
    minutes_since_update: int = 15,
    lat: float = 26.9250,
    lon: float = 75.8000,
) -> CandidateRecord:
    ngo_id = uuid.uuid4()
    loc_id = uuid.uuid4()
    ngo = Ngo(
        id=ngo_id,
        display_name=name,
        recipient_type=recipient_type,
        verification_status=verification_status,
        operational_status=operational_status,
        max_service_radius_km=max_service_radius_km,
        collection_capability="VAN",
        storage_capability=(
            storage_capability
            if storage_capability is not None
            else {"hot_holding": True, "cold_storage": True, "frozen_storage": True}
        ),
        food_categories_accepted=food_categories_accepted or ["ALL"],
        capabilities={"allergen_exclusions": allergen_exclusions or [], "reliability_prior": 0.9},
        available_intake_capacity=remaining_capacity,
        last_availability_updated_at=NOW - timedelta(minutes=minutes_since_update),
        operator_name="Jaipur Civic Trust"
        if recipient_type == RecipientType.COMMUNITY_FRIDGE
        else None,
        operating_hours={"open": "06:00", "close": "22:00"}
        if recipient_type == RecipientType.COMMUNITY_FRIDGE
        else None,
        temp_monitoring_capability=TempMonitoringCapability.LOGGER
        if recipient_type == RecipientType.COMMUNITY_FRIDGE
        else None,
    )
    loc = Location(
        id=loc_id,
        label=name,
        address_line_1="100 Station Road",
        locality="Bani Park",
        city="Jaipur",
        postal_code="302016",
        latitude=lat,
        longitude=lon,
    )
    win = NgoCapacityWindow(
        id=uuid.uuid4(),
        ngo_id=ngo_id,
        unit_code=unit_code,
        current_demand=remaining_capacity,
        total_capacity=200,
        remaining_capacity=remaining_capacity,
        minimum_quantity=minimum_quantity,
        partial_acceptance_allowed=partial_acceptance_allowed,
        window_start=NOW - timedelta(hours=1),
        window_end=NOW + timedelta(hours=6),
        is_active=window_is_active,
        last_availability_updated_at=NOW - timedelta(minutes=minutes_since_update),
    )
    return CandidateRecord(ngo=ngo, location=loc, window=win)


@pytest.mark.parametrize(
    ("regime", "temp_c", "expected_status", "expected_code"),
    [
        # HOT_HOLDING boundaries: >= 65.0 C eligible, 5.0-60.0 C danger zone, 60.1-64.9 C below 65 C
        (ThermalRegime.HOT_HOLDING, 75.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.HOT_HOLDING, 65.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (
            ThermalRegime.HOT_HOLDING,
            64.9,
            EligibilityStatus.INELIGIBLE,
            "HOT_HOLDING_TEMP_BELOW_65C",
        ),
        (
            ThermalRegime.HOT_HOLDING,
            60.1,
            EligibilityStatus.INELIGIBLE,
            "HOT_HOLDING_TEMP_BELOW_65C",
        ),
        (ThermalRegime.HOT_HOLDING, 60.0, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (ThermalRegime.HOT_HOLDING, 37.0, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (ThermalRegime.HOT_HOLDING, 5.0, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (
            ThermalRegime.HOT_HOLDING,
            4.9,
            EligibilityStatus.INELIGIBLE,
            "HOT_HOLDING_TEMP_BELOW_65C",
        ),
        (
            ThermalRegime.HOT_HOLDING,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "MISSING_SUBMISSION_TEMP",
        ),
        # CHILLED boundaries: < 5.0 C eligible, 5.0-60.0 C danger zone, > 60.0 C above 5 C
        (ThermalRegime.CHILLED, 0.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.CHILLED, 4.9, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.CHILLED, 5.0, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (ThermalRegime.CHILLED, 5.1, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (ThermalRegime.CHILLED, 60.0, EligibilityStatus.INELIGIBLE, "TEMPERATURE_DANGER_ZONE"),
        (ThermalRegime.CHILLED, 60.1, EligibilityStatus.INELIGIBLE, "CHILLED_TEMP_ABOVE_5C"),
        (
            ThermalRegime.CHILLED,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "MISSING_SUBMISSION_TEMP",
        ),
        # FROZEN boundaries: <= -18.0 C eligible, > -18.0 C ineligible
        (ThermalRegime.FROZEN, -22.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.FROZEN, -18.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.FROZEN, -17.9, EligibilityStatus.INELIGIBLE, "FROZEN_TEMP_ABOVE_MINUS_18C"),
        (ThermalRegime.FROZEN, 0.0, EligibilityStatus.INELIGIBLE, "FROZEN_TEMP_ABOVE_MINUS_18C"),
        (
            ThermalRegime.FROZEN,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "MISSING_SUBMISSION_TEMP",
        ),
        # AMBIENT: dry/shelf-stable eligible even with None temp
        (ThermalRegime.AMBIENT, None, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (ThermalRegime.AMBIENT, 24.0, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
    ],
)
def test_fssai_temperature_boundary_sweep(
    regime: ThermalRegime,
    temp_c: float | None,
    expected_status: EligibilityStatus,
    expected_code: str,
) -> None:
    """Parametrized sweep of FSSAI temperature thresholds across all 4 thermal regimes."""
    result = evaluate_item_eligibility(
        thermal_regime=regime,
        temp_at_submission_c=temp_c,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        prepared_at=NOW - timedelta(minutes=30),
        last_suitable_consumption_time=NOW + timedelta(hours=3),
        food_category="DRY_RATION" if regime == ThermalRegime.AMBIENT else "PREPARED_MEAL",
        now=NOW,
    )
    assert result.status == expected_status
    assert expected_code in result.reason_codes


@pytest.mark.parametrize(
    ("food_category", "is_pre_packed", "fssai_no", "batch_no", "expected_status", "expected_code"),
    [
        (
            "PREPARED_MEAL",
            False,
            None,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "AMBIENT_PERISHABLE_REVIEW_REQUIRED",
        ),
        (
            "COOKED_FOOD",
            False,
            None,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "AMBIENT_PERISHABLE_REVIEW_REQUIRED",
        ),
        (
            "DAIRY",
            False,
            None,
            None,
            EligibilityStatus.NEEDS_HUMAN_REVIEW,
            "AMBIENT_PERISHABLE_REVIEW_REQUIRED",
        ),
        ("DRY_RATION", False, None, None, EligibilityStatus.ELIGIBLE_FOR_MATCHING, "ELIGIBLE"),
        (
            "BAKERY_PACKED",
            True,
            "12224026000123",
            "BATCH-01",
            EligibilityStatus.ELIGIBLE_FOR_MATCHING,
            "ELIGIBLE",
        ),
        (
            "BAKERY_PACKED",
            True,
            None,
            "BATCH-01",
            EligibilityStatus.INELIGIBLE,
            "MISSING_PREPACKED_FSSAI_METADATA",
        ),
        (
            "BAKERY_PACKED",
            True,
            "12224026000123",
            " ",
            EligibilityStatus.INELIGIBLE,
            "MISSING_PREPACKED_FSSAI_METADATA",
        ),
    ],
)
def test_ambient_perishable_and_prepacked_fssai_rules(
    food_category: str,
    is_pre_packed: bool,
    fssai_no: str | None,
    batch_no: str | None,
    expected_status: EligibilityStatus,
    expected_code: str,
) -> None:
    """Ambient perishables require human review; pre-packed items require FSSAI & batch metadata."""
    result = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.AMBIENT,
        temp_at_submission_c=22.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        prepared_at=NOW - timedelta(hours=1),
        last_suitable_consumption_time=NOW + timedelta(hours=12),
        is_pre_packed=is_pre_packed,
        fssai_license_no=fssai_no,
        batch_lot_no=batch_no,
        food_category=food_category,
        now=NOW,
    )
    assert result.status == expected_status
    assert expected_code in result.reason_codes


def test_contamination_and_time_window_rules() -> None:
    """Verify SUSPECTED/UNKNOWN contamination, expired items, and HOT_HOLDING 4h cap."""
    suspected = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=72.0,
        contamination_status=ContaminationStatus.SUSPECTED,
        prepared_at=NOW - timedelta(minutes=20),
        last_suitable_consumption_time=NOW + timedelta(hours=2),
        now=NOW,
    )
    assert suspected.status == EligibilityStatus.INELIGIBLE
    assert "CONTAMINATION_SUSPECTED" in suspected.reason_codes

    unknown = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=72.0,
        contamination_status=ContaminationStatus.UNKNOWN,
        prepared_at=NOW - timedelta(minutes=20),
        last_suitable_consumption_time=NOW + timedelta(hours=2),
        now=NOW,
    )
    assert unknown.status == EligibilityStatus.NEEDS_HUMAN_REVIEW
    assert "CONTAMINATION_UNKNOWN" in unknown.reason_codes

    expired = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.CHILLED,
        temp_at_submission_c=3.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        prepared_at=NOW - timedelta(hours=5),
        last_suitable_consumption_time=NOW,
        now=NOW,
    )
    assert expired.status == EligibilityStatus.EXPIRED
    assert "PAST_CONSUMPTION_DEADLINE" in expired.reason_codes

    hot_4h_exceeded = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=70.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        prepared_at=NOW - timedelta(hours=4),
        last_suitable_consumption_time=NOW + timedelta(hours=2),
        now=NOW,
    )
    assert hot_4h_exceeded.status == EligibilityStatus.EXPIRED
    assert "HOT_HOLDING_4H_WINDOW_EXCEEDED" in hot_4h_exceeded.reason_codes

    hot_3h59_ok = evaluate_item_eligibility(
        thermal_regime=ThermalRegime.HOT_HOLDING,
        temp_at_submission_c=70.0,
        contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
        prepared_at=NOW - timedelta(hours=3, minutes=59),
        last_suitable_consumption_time=NOW + timedelta(hours=2),
        now=NOW,
    )
    assert hot_3h59_ok.status == EligibilityStatus.ELIGIBLE_FOR_MATCHING


@pytest.mark.parametrize(
    ("statuses", "expected_donation_status"),
    [
        ([], DonationStatus.REJECTED_SAFETY),
        ([EligibilityStatus.EXPIRED, EligibilityStatus.EXPIRED], DonationStatus.EXPIRED),
        (
            [EligibilityStatus.ELIGIBLE_FOR_MATCHING, EligibilityStatus.INELIGIBLE],
            DonationStatus.MATCHABLE,
        ),
        (
            [EligibilityStatus.NEEDS_HUMAN_REVIEW, EligibilityStatus.INELIGIBLE],
            DonationStatus.ELIGIBILITY_REVIEW,
        ),
        ([EligibilityStatus.INELIGIBLE, EligibilityStatus.EXPIRED], DonationStatus.REJECTED_SAFETY),
    ],
)
def test_derive_donation_status_rollup(
    statuses: list[EligibilityStatus],
    expected_donation_status: DonationStatus,
) -> None:
    """Parent DonationStatus rolls up deterministically from item eligibility statuses."""
    assert derive_donation_status(statuses) == expected_donation_status


@pytest.mark.parametrize(
    ("regime", "stage", "temp_c", "source", "expected_ok", "expected_breach"),
    [
        (
            ThermalRegime.HOT_HOLDING,
            CustodyStage.PICKUP,
            66.0,
            ReadingSource.MANUAL_PROBE,
            True,
            None,
        ),
        (
            ThermalRegime.HOT_HOLDING,
            CustodyStage.PICKUP,
            64.5,
            ReadingSource.MANUAL_PROBE,
            False,
            "HOT_HOLDING_BELOW_65C",
        ),
        (
            ThermalRegime.HOT_HOLDING,
            CustodyStage.DISTRIBUTION,
            61.0,
            ReadingSource.MANUAL_PROBE,
            True,
            None,
        ),
        (
            ThermalRegime.HOT_HOLDING,
            CustodyStage.TRANSPORT,
            45.0,
            ReadingSource.LOGGER,
            False,
            "TEMPERATURE_DANGER_ZONE",
        ),
        (ThermalRegime.CHILLED, CustodyStage.TRANSPORT, 4.5, ReadingSource.LOGGER, True, None),
        (ThermalRegime.CHILLED, CustodyStage.HANDOVER, 4.9, ReadingSource.MANUAL_PROBE, True, None),
        (
            ThermalRegime.CHILLED,
            CustodyStage.HANDOVER,
            6.5,
            ReadingSource.MANUAL_PROBE,
            False,
            "TEMPERATURE_DANGER_ZONE",
        ),
        (
            ThermalRegime.CHILLED,
            CustodyStage.HANDOVER,
            7.5,
            ReadingSource.MANUAL_PROBE,
            False,
            "TEMPERATURE_DANGER_ZONE",
        ),
        (ThermalRegime.FROZEN, CustodyStage.PICKUP, -18.0, ReadingSource.LOGGER, True, None),
        (
            ThermalRegime.FROZEN,
            CustodyStage.PICKUP,
            -15.0,
            ReadingSource.LOGGER,
            False,
            "FROZEN_ABOVE_MINUS_18C",
        ),
        (
            ThermalRegime.CHILLED,
            CustodyStage.TRANSPORT,
            None,
            ReadingSource.UNAVAILABLE,
            True,
            None,
        ),
    ],
)
def test_checkpoint_temperature_validation(
    regime: ThermalRegime,
    stage: CustodyStage,
    temp_c: float | None,
    source: ReadingSource,
    expected_ok: bool,
    expected_breach: str | None,
) -> None:
    """Custody checkpoint validation enforces stage-specific FSSAI thermal limits."""
    ok, breach = check_checkpoint_temperature(
        regime=regime,
        stage=stage,
        temperature_c=temp_c,
        reading_source=source,
    )
    assert ok is expected_ok
    assert breach == expected_breach


@pytest.mark.asyncio
async def test_matching_hard_filters_and_rf_demo_exclusions() -> None:
    """Verify hard filters: unverified, stale, unit, fridge, Asha shelter, and T_total."""
    donor_loc = _make_donor_location()
    hot_item = _make_item(
        regime=ThermalRegime.HOT_HOLDING,
        unit_code=UnitCode.SERVINGS,
        remaining_qty=60,
        minutes_until_expiry=90,
    )
    chilled_item = _make_item(
        regime=ThermalRegime.CHILLED,
        unit_code=UnitCode.SERVINGS,
        remaining_qty=50,
        minutes_until_expiry=120,
    )

    eligible_ngo = _make_candidate(name="Sahyog Shelter", lat=26.9200, lon=75.7950)
    unverified_ngo = _make_candidate(
        name="Unverified Org",
        verification_status=VerificationStatus.PENDING,
        lat=26.9210,
        lon=75.7960,
    )
    stale_ngo = _make_candidate(
        name="Stale Org",
        minutes_since_update=180,
        lat=26.9220,
        lon=75.7970,
    )
    unit_mismatch_ngo = _make_candidate(
        name="Kg Only Org",
        unit_code=UnitCode.KG,
        lat=26.9230,
        lon=75.7980,
    )
    community_fridge = _make_candidate(
        name="Jaipur Central Community Fridge",
        recipient_type=RecipientType.COMMUNITY_FRIDGE,
        storage_capability={"hot_holding": False, "cold_storage": True, "frozen_storage": False},
        lat=26.9240,
        lon=75.7990,
    )
    asha_shelter = _make_candidate(
        name="Asha Night Shelter",
        storage_capability={"hot_holding": True, "cold_storage": False, "frozen_storage": False},
        minimum_quantity=70,
        remaining_capacity=120,
        lat=26.9260,
        lon=75.8010,
    )
    too_far_time_ngo = _make_candidate(
        name="Far Away Shelter",
        max_service_radius_km=50.0,
        lat=26.9900,
        lon=75.8800,
    )

    route_svc = _StubRouteService(
        {
            (26.9200, 75.7950): RouteEstimate(
                distance_km=2.0, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9210, 75.7960): RouteEstimate(
                distance_km=2.1, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9220, 75.7970): RouteEstimate(
                distance_km=2.2, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9230, 75.7980): RouteEstimate(
                distance_km=2.3, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9240, 75.7990): RouteEstimate(
                distance_km=2.4, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9260, 75.8010): RouteEstimate(
                distance_km=2.5, duration_min=10, eta_source="GOOGLE_ROUTES"
            ),
            (26.9900, 75.8800): RouteEstimate(
                distance_km=25.0, duration_min=45, eta_source="GOOGLE_ROUTES"
            ),
        }
    )

    hot_results = await evaluate_candidates_for_item(
        item=hot_item,
        donor_location=donor_loc,
        records=[
            eligible_ngo,
            unverified_ngo,
            stale_ngo,
            unit_mismatch_ngo,
            community_fridge,
            asha_shelter,
            too_far_time_ngo,
        ],
        route_service=route_svc,
        freshness_sla_minutes=120,
        now=NOW,
    )
    by_name = {c.display_name: c for c in hot_results}

    assert by_name["Sahyog Shelter"].eligible is True
    assert by_name["Sahyog Shelter"].score > 0.0
    assert by_name["Sahyog Shelter"].time_feasible is True
    assert by_name["Sahyog Shelter"].t_total_min == 10 + 15 + 10 + 10
    assert by_name["Sahyog Shelter"].safety_buffer_min == safety_buffer_for_regime(
        ThermalRegime.HOT_HOLDING
    )

    assert by_name["Unverified Org"].eligible is False
    assert "NGO_NOT_VERIFIED" in by_name["Unverified Org"].exclusion_reasons

    assert by_name["Stale Org"].eligible is False
    assert "AVAILABILITY_STALE" in by_name["Stale Org"].exclusion_reasons

    assert by_name["Kg Only Org"].eligible is False
    assert "UNIT_CODE_MISMATCH" in by_name["Kg Only Org"].exclusion_reasons

    assert by_name["Jaipur Central Community Fridge"].eligible is False
    assert (
        "COMMUNITY_FRIDGE_NO_HOT_HOLDING"
        in by_name["Jaipur Central Community Fridge"].exclusion_reasons
    )
    assert by_name["Jaipur Central Community Fridge"].operator_name == "Jaipur Civic Trust"

    assert by_name["Asha Night Shelter"].eligible is False
    assert "BELOW_MINIMUM_QUANTITY" in by_name["Asha Night Shelter"].exclusion_reasons

    # Far Away Shelter: T_total = 10+15+45+10 = 80m, buffer = 25m -> 105m > 90m -> TIME_INFEASIBLE
    assert by_name["Far Away Shelter"].eligible is False
    assert by_name["Far Away Shelter"].time_feasible is False
    assert by_name["Far Away Shelter"].score == 0.0
    assert "TIME_INFEASIBLE" in by_name["Far Away Shelter"].exclusion_reasons

    # On CHILLED item (50 servings), Asha Night Shelter fails cold_storage=False and min=70
    chilled_results = await evaluate_candidates_for_item(
        item=chilled_item,
        donor_location=donor_loc,
        records=[community_fridge, asha_shelter],
        route_service=route_svc,
        freshness_sla_minutes=120,
        now=NOW,
    )
    chilled_by_name = {c.display_name: c for c in chilled_results}
    assert chilled_by_name["Jaipur Central Community Fridge"].eligible is True
    assert chilled_by_name["Asha Night Shelter"].eligible is False
    assert "NO_COLD_STORAGE" in chilled_by_name["Asha Night Shelter"].exclusion_reasons
    assert "BELOW_MINIMUM_QUANTITY" in chilled_by_name["Asha Night Shelter"].exclusion_reasons


@pytest.mark.asyncio
async def test_matching_allergen_and_radius_and_partial_acceptance_filters() -> None:
    """Allergen exclusions, radius, and partial_acceptance_allowed=False act as hard filters."""
    donor_loc = _make_donor_location()
    peanut_item = _make_item(
        regime=ThermalRegime.AMBIENT,
        food_category="BAKERY",
        allergen_tags=["PEANUTS"],
        remaining_qty=80,
        minutes_until_expiry=300,
    )

    nut_free = _make_candidate(
        name="Nut-Free School",
        allergen_exclusions=["PEANUTS", "TREE_NUTS"],
        lat=26.9200,
        lon=75.7950,
    )
    bakery_only = _make_candidate(
        name="Dairy Only",
        food_categories_accepted=["DAIRY"],
        lat=26.9210,
        lon=75.7960,
    )
    no_partial = _make_candidate(
        name="All-or-Nothing Shelter",
        remaining_capacity=60,
        partial_acceptance_allowed=False,
        lat=26.9220,
        lon=75.7970,
    )
    out_of_radius = _make_candidate(
        name="Out Of Radius",
        max_service_radius_km=3.0,
        lat=26.9230,
        lon=75.7980,
    )

    route_svc = _StubRouteService(
        {
            (26.9200, 75.7950): RouteEstimate(
                distance_km=2.0, duration_min=10, eta_source="HAVERSINE_FALLBACK"
            ),
            (26.9210, 75.7960): RouteEstimate(
                distance_km=2.0, duration_min=10, eta_source="HAVERSINE_FALLBACK"
            ),
            (26.9220, 75.7970): RouteEstimate(
                distance_km=2.0, duration_min=10, eta_source="HAVERSINE_FALLBACK"
            ),
            (26.9230, 75.7980): RouteEstimate(
                distance_km=5.5, duration_min=15, eta_source="HAVERSINE_FALLBACK"
            ),
        }
    )

    results = await evaluate_candidates_for_item(
        item=peanut_item,
        donor_location=donor_loc,
        records=[nut_free, bakery_only, no_partial, out_of_radius],
        route_service=route_svc,
        now=NOW,
    )
    by_name = {c.display_name: c for c in results}
    assert "ALLERGEN_EXCLUDED" in by_name["Nut-Free School"].exclusion_reasons
    assert "FOOD_CATEGORY_NOT_ACCEPTED" in by_name["Dairy Only"].exclusion_reasons
    assert "PARTIAL_ACCEPTANCE_NOT_ALLOWED" in by_name["All-or-Nothing Shelter"].exclusion_reasons
    assert "OUTSIDE_SERVICE_RADIUS" in by_name["Out Of Radius"].exclusion_reasons


def test_split_solver_avoids_stranded_remainder() -> None:
    """100 servings with min=40 must split 50+50 instead of greedy 70 (which strands 30)."""
    item_id = uuid.uuid4()
    c_greedy = SplitCandidateInput(
        ngo_id=uuid.uuid4(),
        capacity_window_id=uuid.uuid4(),
        display_name="Greedy-70",
        unit_code=UnitCode.SERVINGS,
        remaining_capacity=70,
        minimum_quantity=70,
        partial_acceptance_allowed=True,
        score=0.95,
    )
    c_pair_a = SplitCandidateInput(
        ngo_id=uuid.uuid4(),
        capacity_window_id=uuid.uuid4(),
        display_name="Pair-A",
        unit_code=UnitCode.SERVINGS,
        remaining_capacity=50,
        minimum_quantity=40,
        partial_acceptance_allowed=True,
        score=0.80,
    )
    c_pair_b = SplitCandidateInput(
        ngo_id=uuid.uuid4(),
        capacity_window_id=uuid.uuid4(),
        display_name="Pair-B",
        unit_code=UnitCode.SERVINGS,
        remaining_capacity=50,
        minimum_quantity=40,
        partial_acceptance_allowed=True,
        score=0.78,
    )

    splits = suggest_item_splits(
        donation_item_id=item_id,
        item_remaining_qty=100,
        candidates=[c_greedy, c_pair_a, c_pair_b],
    )
    assert sum(s.suggested_quantity for s in splits) == 100
    assert len(splits) == 2
    assert {s.suggested_quantity for s in splits} == {50}


def test_split_solver_edge_cases() -> None:
    """Split solver handles empty candidates, all-above-minimum, and non-partial recipients."""
    item_id = uuid.uuid4()
    assert suggest_item_splits(donation_item_id=item_id, item_remaining_qty=50, candidates=[]) == []
    assert suggest_item_splits(donation_item_id=item_id, item_remaining_qty=0, candidates=[]) == []

    too_big_min = SplitCandidateInput(
        ngo_id=uuid.uuid4(),
        capacity_window_id=uuid.uuid4(),
        display_name="Big Min",
        unit_code=UnitCode.SERVINGS,
        remaining_capacity=100,
        minimum_quantity=60,
        partial_acceptance_allowed=True,
        score=0.9,
    )
    assert (
        suggest_item_splits(
            donation_item_id=item_id,
            item_remaining_qty=50,
            candidates=[too_big_min],
        )
        == []
    )

    exact_only = SplitCandidateInput(
        ngo_id=uuid.uuid4(),
        capacity_window_id=uuid.uuid4(),
        display_name="Exact Only",
        unit_code=UnitCode.SERVINGS,
        remaining_capacity=80,
        minimum_quantity=20,
        partial_acceptance_allowed=False,
        score=0.85,
    )
    splits = suggest_item_splits(
        donation_item_id=item_id,
        item_remaining_qty=50,
        candidates=[exact_only],
    )
    assert len(splits) == 1
    assert splits[0].suggested_quantity == 50
