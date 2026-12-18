"""Idempotent synthetic dataset seeder for MealOnWheel (EN2-47).

Seeds realistic Jaipur donors (including CORPORATE_CAFETERIA), 4 verified NGOs,
1 verified Community Fridge, 1 capability-constrained NGO, 1 PENDING NGO,
1 T_total-excluded outer shelter, RF-DEMO-0001, and EXC-DEMO-001.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session_factory
from app.core.security import DEMO_ROLE_DEFAULT_IDS
from app.models.core import (
    Allocation,
    AllocationGroup,
    Donation,
    DonationItem,
    DonorProfile,
    Location,
    Ngo,
    NgoCapacityWindow,
    NgoMembership,
    OperationalException,
    Profile,
)
from app.models.enums import (
    AccountStatus,
    ContaminationStatus,
    DonationStatus,
    DonorType,
    EligibilityStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    TempMonitoringCapability,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)

SEED_IDS = {
    "donor_user": DEMO_ROLE_DEFAULT_IDS["DONOR"],
    "admin_user": DEMO_ROLE_DEFAULT_IDS["ADMIN"],
    "sahyog_user": DEMO_ROLE_DEFAULT_IDS["NGO"],
    "fridge_user": DEMO_ROLE_DEFAULT_IDS["FRIDGE"],
    "udaan_user": uuid.UUID("22222222-2222-2222-2222-222222222202"),
    "seva_user": uuid.UUID("22222222-2222-2222-2222-222222222203"),
    "karuna_user": uuid.UUID("22222222-2222-2222-2222-222222222204"),
    "asha_user": uuid.UUID("22222222-2222-2222-2222-222222222206"),
    "navjeevan_user": uuid.UUID("22222222-2222-2222-2222-222222222207"),
    "outer_user": uuid.UUID("22222222-2222-2222-2222-222222222208"),
    "sahyog_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1"),
    "udaan_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa2"),
    "seva_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa3"),
    "karuna_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa4"),
    "fridge_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa5"),
    "asha_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa6"),
    "navjeevan_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa7"),
    "outer_ngo": uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa8"),
    "donor_loc": uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbb0"),
    "demo_donation": uuid.UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeee1"),
    "demo_exception": uuid.UUID("34343434-3434-3434-3434-343434343401"),
}


def build_synthetic_seed_bundle(now: datetime | None = None) -> list[Any]:
    """Construct the complete deterministic synthetic dataset for Jaipur EN2-47."""
    ts = now or datetime.now(UTC)
    records: list[Any] = []

    profiles = [
        Profile(
            id=SEED_IDS["donor_user"],
            display_name="Demo Convention Centre",
            primary_role=PrimaryRole.DONOR,
            account_status=AccountStatus.ACTIVE,
            email="donor@mealonwheel.demo",
            phone="+91-98290-00001",
        ),
        Profile(
            id=SEED_IDS["admin_user"],
            display_name="Jaipur Ops Admin",
            primary_role=PrimaryRole.ADMIN,
            account_status=AccountStatus.ACTIVE,
            email="admin@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["sahyog_user"],
            display_name="Sahyog Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="sahyog@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["udaan_user"],
            display_name="Udaan Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="udaan@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["seva_user"],
            display_name="Seva Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="seva@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["karuna_user"],
            display_name="Karuna Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="karuna@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["fridge_user"],
            display_name="Civic Fridge Operator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="fridge@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["asha_user"],
            display_name="Asha Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="asha@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["navjeevan_user"],
            display_name="Navjeevan Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="navjeevan@mealonwheel.demo",
        ),
        Profile(
            id=SEED_IDS["outer_user"],
            display_name="Outer Shelter Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="outer@mealonwheel.demo",
        ),
    ]
    records.extend(profiles)

    donor_loc = Location(
        id=SEED_IDS["donor_loc"],
        owner_type="DONOR",
        owner_id=SEED_IDS["donor_user"],
        label="Convention Banquet Kitchen",
        address_line_1="14 Tonk Road, Sitapura",
        locality="Tonk Road",
        city="Jaipur",
        state="Rajasthan",
        postal_code="302022",
        latitude=26.8500,
        longitude=75.8000,
        is_primary=True,
    )
    records.append(donor_loc)

    records.append(
        DonorProfile(
            id=uuid.uuid4(),
            user_id=SEED_IDS["donor_user"],
            donor_type=DonorType.CORPORATE_CAFETERIA,
            business_name="Demo Convention Centre",
            business_type="BANQUET_AND_CAFETERIA",
            authorised_contact_role="Executive Banquet Chef",
            default_location_id=donor_loc.id,
        )
    )

    ngo_specs: list[dict[str, Any]] = [
        {
            "ngo_id": SEED_IDS["sahyog_ngo"],
            "user_id": SEED_IDS["sahyog_user"],
            "name": "Sahyog Shelter",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 120,
            "min": 40,
            "lat": 26.8700,
            "lng": 75.8100,
            "locality": "Malviya Nagar",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL", "CHILLED_DESSERT"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
        {
            "ngo_id": SEED_IDS["udaan_ngo"],
            "user_id": SEED_IDS["udaan_user"],
            "name": "Udaan Foundation",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 100,
            "min": 50,
            "lat": 26.8900,
            "lng": 75.7900,
            "locality": "Bapu Nagar",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL", "CHILLED_DESSERT"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
        {
            "ngo_id": SEED_IDS["seva_ngo"],
            "user_id": SEED_IDS["seva_user"],
            "name": "Seva Community Kitchen",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 70,
            "min": 40,
            "lat": 26.9050,
            "lng": 75.7850,
            "locality": "C-Scheme",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL"],
            "cap_mode": "TWO_WHEELER",
        },
        {
            "ngo_id": SEED_IDS["karuna_ngo"],
            "user_id": SEED_IDS["karuna_user"],
            "name": "Karuna Relief Kitchen",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 100,
            "min": 40,
            "lat": 26.8850,
            "lng": 75.8250,
            "locality": "Jawahar Nagar",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL", "CHILLED_DESSERT"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
        {
            "ngo_id": SEED_IDS["fridge_ngo"],
            "user_id": SEED_IDS["fridge_user"],
            "name": "Jaipur Central Community Fridge",
            "type": RecipientType.COMMUNITY_FRIDGE,
            "ver": VerificationStatus.VERIFIED,
            "cap": 60,
            "min": 20,
            "lat": 26.9124,
            "lng": 75.7873,
            "locality": "MI Road",
            "storage": {"cold_storage": True, "hot_holding": False, "frozen_storage": False},
            "cats": ["CHILLED_DESSERT", "PRE_PACKED"],
            "cap_mode": "TWO_WHEELER",
            "operator": "Civic Food Trust",
            "hours": {"open": "06:00", "close": "23:00"},
            "maint": "Daily 2x sanitization and < 7 C digital log by Civic Food Trust",
            "temp_mon": TempMonitoringCapability.LOGGER,
        },
        {
            "ngo_id": SEED_IDS["asha_ngo"],
            "user_id": SEED_IDS["asha_user"],
            "name": "Asha Night Shelter",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 80,
            "min": 70,
            "lat": 26.8600,
            "lng": 75.8050,
            "locality": "Pratap Nagar",
            "storage": {"cold_storage": False, "hot_holding": False, "frozen_storage": False},
            "cats": ["DRY_RATION"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
        {
            "ngo_id": SEED_IDS["navjeevan_ngo"],
            "user_id": SEED_IDS["navjeevan_user"],
            "name": "Navjeevan Trust",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.PENDING,
            "cap": 90,
            "min": 30,
            "lat": 26.8750,
            "lng": 75.8020,
            "locality": "Durgapura",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
        {
            "ngo_id": SEED_IDS["outer_ngo"],
            "user_id": SEED_IDS["outer_user"],
            "name": "Jaipur Outer Highway Shelter",
            "type": RecipientType.NGO_SHELTER,
            "ver": VerificationStatus.VERIFIED,
            "cap": 100,
            "min": 20,
            "lat": 27.2500,
            "lng": 76.1000,
            "locality": "Shahpura Highway",
            "storage": {"cold_storage": True, "hot_holding": True, "frozen_storage": False},
            "cats": ["PREPARED_MEAL", "CHILLED_DESSERT"],
            "cap_mode": "NGO_OWN_VEHICLE",
        },
    ]

    for spec in ngo_specs:
        loc_id = uuid.uuid4()
        records.append(
            Location(
                id=loc_id,
                owner_type="NGO",
                owner_id=spec["ngo_id"],
                label=spec["name"],
                address_line_1=f"Plot 12, {spec['locality']}",
                locality=spec["locality"],
                city="Jaipur",
                state="Rajasthan",
                postal_code="302001",
                latitude=spec["lat"],
                longitude=spec["lng"],
                is_primary=True,
            )
        )
        records.append(
            Ngo(
                id=spec["ngo_id"],
                legal_name=f"{spec['name']} Trust",
                display_name=spec["name"],
                recipient_type=spec["type"],
                operator_name=spec.get("operator"),
                accessibility_notes="Ground-floor public access" if spec.get("operator") else None,
                temp_monitoring_capability=spec.get(
                    "temp_mon", TempMonitoringCapability.MANUAL_PROBE
                ),
                operating_hours=spec.get("hours"),
                maintenance_responsibility=spec.get("maint"),
                verification_status=spec["ver"],
                operational_status=OperationalStatus.ACTIVE,
                location_id=loc_id,
                food_categories_accepted=spec["cats"],
                collection_capability=spec["cap_mode"],
                storage_capability=spec["storage"],
                max_service_radius_km=80.0,
                current_demand=spec["cap"],
                available_intake_capacity=spec["cap"],
                last_availability_updated_at=ts,
            )
        )
        records.append(
            NgoMembership(
                id=uuid.uuid4(),
                ngo_id=spec["ngo_id"],
                user_id=spec["user_id"],
                membership_status=MembershipStatus.ACTIVE,
            )
        )
        records.append(
            NgoCapacityWindow(
                id=uuid.uuid4(),
                ngo_id=spec["ngo_id"],
                unit_code=UnitCode.SERVINGS,
                total_capacity=spec["cap"],
                remaining_capacity=spec["cap"],
                minimum_quantity=spec["min"],
                current_demand=spec["cap"],
                partial_acceptance_allowed=True,
                window_start=ts - timedelta(hours=1),
                window_end=ts + timedelta(hours=5),
                last_availability_updated_at=ts,
                is_active=True,
            )
        )

    donation = Donation(
        id=SEED_IDS["demo_donation"],
        reference_code="RF-DEMO-0001",
        donor_user_id=SEED_IDS["donor_user"],
        location_id=donor_loc.id,
        status=DonationStatus.MATCHABLE,
        pickup_responsibility="NGO_OWN",
        donor_safety_confirmed=True,
        good_samaritan_ack=True,
        pickup_ready_from=ts,
        pickup_deadline_at=ts + timedelta(hours=2, minutes=30),
        notes="Banquet surplus packed in insulated cambros.",
        created_at=ts,
        updated_at=ts,
    )
    records.append(donation)

    records.extend(
        [
            DonationItem(
                id=uuid.UUID("10000000-0000-0000-0000-000000000001"),
                donation_id=donation.id,
                name="Vegetable Rice",
                food_category="PREPARED_MEAL",
                dietary_type="VEG",
                unit_code=UnitCode.SERVINGS,
                quantity_offered=150,
                remaining_quantity=150,
                thermal_regime=ThermalRegime.HOT_HOLDING,
                temp_at_submission_c=68.0,
                contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
                eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
                prepared_at=ts - timedelta(minutes=25),
                last_suitable_consumption_time=ts + timedelta(hours=2, minutes=30),
            ),
            DonationItem(
                id=uuid.UUID("10000000-0000-0000-0000-000000000002"),
                donation_id=donation.id,
                name="Dal Tadka",
                food_category="PREPARED_MEAL",
                dietary_type="VEG",
                unit_code=UnitCode.SERVINGS,
                quantity_offered=100,
                remaining_quantity=100,
                thermal_regime=ThermalRegime.HOT_HOLDING,
                temp_at_submission_c=68.0,
                contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
                eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
                prepared_at=ts - timedelta(minutes=25),
                last_suitable_consumption_time=ts + timedelta(hours=2, minutes=30),
            ),
            DonationItem(
                id=uuid.UUID("10000000-0000-0000-0000-000000000003"),
                donation_id=donation.id,
                name="Chilled Dessert Trays",
                food_category="CHILLED_DESSERT",
                dietary_type="VEG",
                unit_code=UnitCode.SERVINGS,
                quantity_offered=50,
                remaining_quantity=50,
                thermal_regime=ThermalRegime.CHILLED,
                temp_at_submission_c=4.2,
                contamination_status=ContaminationStatus.NO_KNOWN_CONTAMINATION,
                eligibility_status=EligibilityStatus.ELIGIBLE_FOR_MATCHING,
                prepared_at=ts - timedelta(minutes=30),
                last_suitable_consumption_time=ts + timedelta(hours=4),
            ),
        ]
    )

    records.append(
        OperationalException(
            id=SEED_IDS["demo_exception"],
            reference_code="EXC-DEMO-001",
            severity="P1",
            category="CAPACITY_FRESHNESS_SLA",
            status="OPEN",
            resource_type="NGO",
            resource_id=SEED_IDS["asha_ngo"],
            summary="Asha Night Shelter has no cold/hot holding and needs confirmation.",
            created_at=ts,
        )
    )
    return records


async def seed_database(db: AsyncSession, reset: bool = False) -> int:
    """Persist the synthetic seed bundle idempotently into PostgreSQL."""
    if not reset:
        existing = await db.scalar(
            select(Donation).where(Donation.reference_code == "RF-DEMO-0001")
        )
        if existing is not None:
            return 0
    else:
        for model in (
            OperationalException,
            Allocation,
            AllocationGroup,
            DonationItem,
            Donation,
            NgoCapacityWindow,
            NgoMembership,
            Ngo,
            DonorProfile,
            Location,
            Profile,
        ):
            await db.execute(delete(model))

    bundle = build_synthetic_seed_bundle()
    # Flush in foreign-key dependency order so PostgreSQL enforces constraints cleanly.
    tier_1 = (Profile, Location)
    tier_2 = (DonorProfile, Ngo)
    tier_3 = (NgoMembership, NgoCapacityWindow, Donation)
    for tier in (tier_1, tier_2, tier_3):
        for obj in bundle:
            if isinstance(obj, tier):
                db.add(obj)
        await db.flush()
    for obj in bundle:
        if not isinstance(obj, (*tier_1, *tier_2, *tier_3)):
            db.add(obj)
    await db.commit()
    return len(bundle)


async def _main(reset: bool) -> None:
    factory = get_session_factory()
    async with factory() as db:
        count = await seed_database(db, reset=reset)
        print(f"Seeded {count} synthetic records (reset={reset}).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed MealOnWheel synthetic dataset")
    parser.add_argument("--reset", action="store_true", help="Clear and reseed demo tables")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.run(_main(reset=args.reset), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(_main(reset=args.reset))
