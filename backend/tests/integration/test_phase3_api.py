"""Integration tests for Phase 3: Full RF-DEMO-0001 5-Act API lifecycle via httpx.AsyncClient."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import DEMO_ROLE_DEFAULT_IDS
from app.main import create_app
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
    NgoMembership,
    OperationalException,
    Profile,
)
from app.models.enums import (
    AccountStatus,
    AllocationStatus,
    CustodyStage,
    DonationStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    ReadingSource,
    RecipientType,
    TempMonitoringCapability,
    UnitCode,
    VerificationStatus,
)
from app.services.allocation import hash_handover_pin

NOW = datetime.now(UTC)
PIN_SECRET = "phase3-api-integration-hmac-secret-32"


class Phase3ApiFakeSession:
    """In-memory async session stub supporting Phase 3 API lifecycle integration tests."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = datetime.now(UTC)
        self._records.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        for obj in objs:
            self.add(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def refresh(self, obj: Any, attribute_names: list[str] | None = None) -> None:
        if isinstance(obj, Donation):
            obj.items = [
                r for r in self._records if isinstance(r, DonationItem) and r.donation_id == obj.id
            ]
            obj.allocations = [
                r for r in self._records if isinstance(r, Allocation) and r.donation_id == obj.id
            ]
        elif isinstance(obj, Allocation):
            obj.custody_checkpoints = [
                r
                for r in self._records
                if isinstance(r, CustodyCheckpoint) and r.allocation_id == obj.id
            ]
        return None

    def _hydrate_relations(self, rec: Any) -> None:
        if isinstance(rec, Donation):
            rec.items = [
                r for r in self._records if isinstance(r, DonationItem) and r.donation_id == rec.id
            ]
            allocs = [
                r for r in self._records if isinstance(r, Allocation) and r.donation_id == rec.id
            ]
            for a in allocs:
                a.custody_checkpoints = [
                    c
                    for c in self._records
                    if isinstance(c, CustodyCheckpoint) and c.allocation_id == a.id
                ]
            rec.allocations = allocs
        elif isinstance(rec, Allocation):
            rec.custody_checkpoints = [
                c
                for c in self._records
                if isinstance(c, CustodyCheckpoint) and c.allocation_id == rec.id
            ]

    async def execute(self, stmt: Any) -> Any:
        sql_raw = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        if "ngo_capacity_windows" in sql_raw and "JOIN ngos" in sql_raw.replace(
            "JOIN ngos", "JOIN ngos"
        ):
            ngos_by_id = {r.id: r for r in self._records if isinstance(r, Ngo)}
            pairs = [
                (w, ngos_by_id[w.ngo_id])
                for w in self._records
                if isinstance(w, NgoCapacityWindow) and w.is_active and w.ngo_id in ngos_by_id
            ]

            class _ExecResult:
                def all(self) -> list[tuple[NgoCapacityWindow, Ngo]]:
                    return pairs

            return _ExecResult()
        return await self.scalars(stmt)

    async def scalar(self, stmt: Any) -> Any:
        res = await self.scalars(stmt)
        items = res.all()
        return items[0] if items else None

    async def scalars(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_raw = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        sql_norm = sql_raw.replace("-", "")

        matched: list[Any] = []
        for rec in self._records:
            if not isinstance(rec, entity):
                continue
            if entity is Profile and rec.id.hex in sql_norm:
                matched.append(rec)
            elif entity is NgoMembership and rec.user_id.hex in sql_norm:
                matched.append(rec)
            elif entity is Ngo and rec.id.hex in sql_norm:
                matched.append(rec)
            elif entity is NgoCapacityWindow:
                if rec.id.hex in sql_norm or rec.ngo_id.hex in sql_norm:
                    matched.append(rec)
            elif entity is Location:
                if "owner_type =" in sql_raw or "locations.owner_type =" in sql_raw:
                    if (
                        rec.owner_type == "NGO"
                        and rec.owner_id is not None
                        and rec.owner_id.hex in sql_norm
                    ):
                        matched.append(rec)
                elif rec.id.hex in sql_norm:
                    matched.append(rec)
            elif entity is Donation:
                if rec.id.hex in sql_norm or (
                    "donor_user_id" in sql_raw and rec.donor_user_id.hex in sql_norm
                ):
                    self._hydrate_relations(rec)
                    matched.append(rec)
            elif entity is DonationItem:
                if rec.id.hex in sql_norm or rec.donation_id.hex in sql_norm:
                    matched.append(rec)
            elif entity is Allocation:
                if (
                    rec.id.hex in sql_norm
                    or rec.ngo_id.hex in sql_norm
                    or rec.donation_id.hex in sql_norm
                ):
                    self._hydrate_relations(rec)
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


@pytest.fixture
async def phase3_env() -> AsyncGenerator[dict[str, Any], None]:
    rate_limiter.reset()
    donor_id = DEMO_ROLE_DEFAULT_IDS["DONOR"]
    sahyog_user_id = uuid.UUID("22222222-2222-2222-2222-222222222211")
    udaan_user_id = uuid.UUID("22222222-2222-2222-2222-222222222212")
    seva_user_id = uuid.UUID("22222222-2222-2222-2222-222222222213")
    karuna_user_id = uuid.UUID("22222222-2222-2222-2222-222222222214")
    fridge_user_id = DEMO_ROLE_DEFAULT_IDS["FRIDGE"]

    donor_loc_id = uuid.UUID("44444444-4444-4444-4444-444444444401")
    sahyog_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000001")
    udaan_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000002")
    seva_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000003")
    karuna_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000004")
    fridge_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000005")
    asha_id = uuid.UUID("aaaa0000-0000-0000-0000-000000000006")

    def _make_ngo_bundle(
        ngo_id: uuid.UUID,
        user_id: uuid.UUID,
        name: str,
        *,
        recipient_type: RecipientType = RecipientType.NGO_SHELTER,
        storage: dict[str, Any] | None = None,
        cap: int = 80,
        min_qty: int = 10,
        lat: float = 26.9200,
        lon: float = 75.7950,
    ) -> list[Any]:
        profile = Profile(
            id=user_id,
            display_name=f"{name} Lead",
            email=f"{name.lower().replace(' ', '_')}@mealonwheel.test",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
        )
        membership = NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            user_id=user_id,
            membership_status=MembershipStatus.ACTIVE,
        )
        ngo = Ngo(
            id=ngo_id,
            display_name=name,
            recipient_type=recipient_type,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
            max_service_radius_km=25.0,
            collection_capability="VAN",
            storage_capability=storage or {"hot_holding": True, "cold_storage": True},
            food_categories_accepted=["ALL"],
            capabilities={"reliability_prior": 0.9},
            available_intake_capacity=cap,
            last_availability_updated_at=NOW - timedelta(minutes=10),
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
            id=uuid.uuid4(),
            owner_type="NGO",
            owner_id=ngo_id,
            label=name,
            address_line_1=f"100 {name} Road",
            locality="Bani Park",
            city="Jaipur",
            postal_code="302016",
            latitude=lat,
            longitude=lon,
            is_primary=True,
        )
        win = NgoCapacityWindow(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            unit_code=UnitCode.SERVINGS,
            current_demand=cap,
            total_capacity=cap,
            remaining_capacity=cap,
            minimum_quantity=min_qty,
            partial_acceptance_allowed=True,
            window_start=NOW - timedelta(hours=1),
            window_end=NOW + timedelta(hours=8),
            is_active=True,
            last_availability_updated_at=NOW - timedelta(minutes=10),
        )
        return [profile, membership, ngo, loc, win]

    records: list[Any] = [
        Profile(
            id=donor_id,
            display_name="Royal Jaipur Kitchen",
            email="donor@mealonwheel.test",
            phone="+91-98290-11111",
            primary_role=PrimaryRole.DONOR,
            account_status=AccountStatus.ACTIVE,
        ),
        Location(
            id=donor_loc_id,
            owner_type="DONOR",
            owner_id=donor_id,
            label="Royal Banquet Hall",
            address_line_1="14 MI Road, Near Panch Batti",
            locality="MI Road",
            city="Jaipur",
            postal_code="302001",
            latitude=26.9124,
            longitude=75.7873,
            is_primary=True,
        ),
        *_make_ngo_bundle(sahyog_id, sahyog_user_id, "Sahyog", cap=60, lat=26.9180, lon=75.7920),
        *_make_ngo_bundle(udaan_id, udaan_user_id, "Udaan", cap=60, lat=26.9210, lon=75.7960),
        *_make_ngo_bundle(seva_id, seva_user_id, "Seva", cap=60, lat=26.9240, lon=75.7990),
        *_make_ngo_bundle(karuna_id, karuna_user_id, "Karuna", cap=60, lat=26.9270, lon=75.8020),
        *_make_ngo_bundle(
            fridge_id,
            fridge_user_id,
            "Jaipur Central Community Fridge",
            recipient_type=RecipientType.COMMUNITY_FRIDGE,
            storage={"hot_holding": False, "cold_storage": True},
            cap=60,
            lat=26.9150,
            lon=75.7900,
        ),
        *_make_ngo_bundle(
            asha_id,
            uuid.uuid4(),
            "Asha Night Shelter",
            storage={"hot_holding": True, "cold_storage": False},
            cap=100,
            min_qty=70,
            lat=26.9300,
            lon=75.8050,
        ),
    ]

    fake_db = Phase3ApiFakeSession(records)
    test_settings = Settings(
        app_env="test",
        demo_mode=True,
        handover_pin_hmac_secret=PIN_SECRET,
        routing_provider="haversine",
    )

    app = create_app()

    async def _override_db() -> AsyncGenerator[Phase3ApiFakeSession, None]:
        yield fake_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "records": records,
            "donor_id": donor_id,
            "donor_loc_id": donor_loc_id,
            "sahyog": (sahyog_id, sahyog_user_id),
            "udaan": (udaan_id, udaan_user_id),
            "seva": (seva_id, seva_user_id),
            "karuna": (karuna_id, karuna_user_id),
            "fridge": (fridge_id, fridge_user_id),
        }


@pytest.mark.asyncio
async def test_rf_demo_0001_full_5_act_lifecycle(phase3_env: dict[str, Any]) -> None:
    """Exercise full RF-DEMO-0001 5-Act API lifecycle end-to-end via httpx.AsyncClient."""
    client: httpx.AsyncClient = phase3_env["client"]
    records: list[Any] = phase3_env["records"]
    donor_id: uuid.UUID = phase3_env["donor_id"]
    donor_loc_id: uuid.UUID = phase3_env["donor_loc_id"]
    sahyog_id, sahyog_uid = phase3_env["sahyog"]
    udaan_id, udaan_uid = phase3_env["udaan"]
    seva_id, seva_uid = phase3_env["seva"]
    karuna_id, karuna_uid = phase3_env["karuna"]
    fridge_id, fridge_uid = phase3_env["fridge"]

    donor_headers = {"X-Demo-User-Id": str(donor_id)}
    sahyog_headers = {"X-Demo-User-Id": str(sahyog_uid)}
    udaan_headers = {"X-Demo-User-Id": str(udaan_uid)}
    seva_headers = {"X-Demo-User-Id": str(seva_uid)}
    karuna_headers = {"X-Demo-User-Id": str(karuna_uid)}
    fridge_headers = {"X-Demo-User-Id": str(fridge_uid)}

    # ACT 1: Donor creates donation (120 HOT_HOLDING + 40 CHILLED)
    create_resp = await client.post(
        "/api/v1/donations",
        headers={**donor_headers, "Idempotency-Key": "rf-demo-create-1"},
        json={
            "location_id": str(donor_loc_id),
            "pickup_responsibility": "NGO_OWN",
            "donor_safety_confirmed": True,
            "good_samaritan_ack": True,
            "pickup_ready_from": NOW.isoformat(),
            "pickup_deadline_at": (NOW + timedelta(hours=3)).isoformat(),
            "notes": "RF-DEMO-0001 Royal Banquet Surplus",
            "items": [
                {
                    "name": "Hot Dal Tadka & Jeera Rice",
                    "food_category": "PREPARED_MEAL",
                    "dietary_type": "VEG",
                    "unit_code": "SERVINGS",
                    "quantity_offered": 120,
                    "thermal_regime": "HOT_HOLDING",
                    "temp_at_submission_c": 72.0,
                    "prepared_at": (NOW - timedelta(minutes=25)).isoformat(),
                    "last_suitable_consumption_time": (NOW + timedelta(hours=3)).isoformat(),
                },
                {
                    "name": "Chilled Fruit Raita",
                    "food_category": "DAIRY",
                    "dietary_type": "VEG",
                    "unit_code": "SERVINGS",
                    "quantity_offered": 40,
                    "thermal_regime": "CHILLED",
                    "temp_at_submission_c": 3.5,
                    "prepared_at": (NOW - timedelta(minutes=25)).isoformat(),
                    "last_suitable_consumption_time": (NOW + timedelta(hours=4)).isoformat(),
                },
            ],
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    donation_data = create_resp.json()
    assert donation_data["status"] == DonationStatus.MATCHABLE.value
    donation_id = donation_data["id"]
    hot_item_id = next(
        i["id"] for i in donation_data["items"] if i["thermal_regime"] == "HOT_HOLDING"
    )
    chilled_item_id = next(
        i["id"] for i in donation_data["items"] if i["thermal_regime"] == "CHILLED"
    )

    # ACT 2: Matching candidates discovery
    match_resp = await client.post(
        f"/api/v1/donations/{donation_id}/matching-candidates",
        headers=donor_headers,
        json={"max_results": 20, "include_ineligible": True},
    )
    assert match_resp.status_code == 200, match_resp.text
    candidates = {c["display_name"]: c for c in match_resp.json()["candidates"]}
    assert candidates["Sahyog"]["eligible"] is True
    assert candidates["Udaan"]["eligible"] is True
    assert candidates["Seva"]["eligible"] is True
    assert candidates["Karuna"]["eligible"] is True
    assert candidates["Jaipur Central Community Fridge"]["eligible"] is True
    chilled_split_ngos = {
        s["ngo_id"] for s in match_resp.json()["suggested_splits"][chilled_item_id]
    }
    assert candidates["Asha Night Shelter"]["ngo_id"] not in chilled_split_ngos

    # ACT 3: Atomic multi-recipient split (Sahyog 50, Udaan 40, Seva 30 hot; Fridge 40 chilled)
    alloc_resp = await client.post(
        f"/api/v1/donations/{donation_id}/allocations",
        headers={**donor_headers, "Idempotency-Key": "rf-demo-alloc-1"},
        json={
            "splits": [
                {
                    "donation_item_id": hot_item_id,
                    "ngo_id": str(sahyog_id),
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 50,
                },
                {
                    "donation_item_id": hot_item_id,
                    "ngo_id": str(udaan_id),
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 40,
                },
                {
                    "donation_item_id": hot_item_id,
                    "ngo_id": str(seva_id),
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 30,
                },
                {
                    "donation_item_id": chilled_item_id,
                    "ngo_id": str(fridge_id),
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 40,
                },
            ]
        },
    )
    assert alloc_resp.status_code == 201, alloc_resp.text
    allocs_by_ngo = {a["ngo_id"]: a for a in alloc_resp.json()}
    sahyog_alloc_id = allocs_by_ngo[str(sahyog_id)]["id"]
    udaan_alloc_id = allocs_by_ngo[str(udaan_id)]["id"]
    seva_alloc_id = allocs_by_ngo[str(seva_id)]["id"]
    fridge_alloc_id = allocs_by_ngo[str(fridge_id)]["id"]

    # Stage-gated DTO privacy: before ACCEPTED, exact_address and donor_contact_phone are masked
    pre_accept_resp = await client.get(
        f"/api/v1/allocations/{sahyog_alloc_id}", headers=sahyog_headers
    )
    assert pre_accept_resp.status_code == 200
    pre_dto = pre_accept_resp.json()
    assert pre_dto["coarse_locality"] == "MI Road"
    assert "exact_address" not in pre_dto
    assert "donor_contact_phone" not in pre_dto

    # Sahyog & Fridge accept -> exact_address and donor_contact_phone unlocked
    accept_resp = await client.post(
        f"/api/v1/allocations/{sahyog_alloc_id}/accept",
        headers=sahyog_headers,
        json={"pickup_owner_id": str(sahyog_uid)},
    )
    assert accept_resp.status_code == 200
    accepted_dto = accept_resp.json()
    assert accepted_dto["status"] == AllocationStatus.ACCEPTED.value
    assert accepted_dto["exact_address"] == "14 MI Road, Near Panch Batti"
    assert accepted_dto["donor_contact_phone"] == "+91-98290-11111"

    fridge_accept = await client.post(
        f"/api/v1/allocations/{fridge_alloc_id}/accept",
        headers=fridge_headers,
        json={"pickup_owner_id": str(fridge_uid)},
    )
    assert fridge_accept.status_code == 200

    # Seva rejects -> pool release -> Karuna reallocated 30 servings
    reject_resp = await client.post(
        f"/api/v1/allocations/{seva_alloc_id}/reject",
        headers=seva_headers,
        json={"reason_code": "DRIVER_UNAVAILABLE"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == AllocationStatus.REJECTED.value

    realloc_resp = await client.post(
        f"/api/v1/donations/{donation_id}/allocations",
        headers={**donor_headers, "Idempotency-Key": "rf-demo-realloc-karuna"},
        json={
            "splits": [
                {
                    "donation_item_id": hot_item_id,
                    "ngo_id": str(karuna_id),
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 30,
                },
            ]
        },
    )
    assert realloc_resp.status_code == 201, realloc_resp.text
    karuna_alloc_id = realloc_resp.json()[0]["id"]
    karuna_accept = await client.post(
        f"/api/v1/allocations/{karuna_alloc_id}/accept",
        headers=karuna_headers,
        json={"pickup_owner_id": str(karuna_uid)},
    )
    assert karuna_accept.status_code == 200

    # Udaan proposes amendment (40 -> 35) -> Donor confirms -> 5 released back to pool
    amend_prop = await client.post(
        f"/api/v1/allocations/{udaan_alloc_id}/amendment-propose",
        headers=udaan_headers,
        json={"amended_quantity": 35, "reason": "Smaller container"},
    )
    assert amend_prop.status_code == 200
    assert amend_prop.json()["status"] == AllocationStatus.AMENDMENT_REQUESTED.value

    amend_conf = await client.post(
        f"/api/v1/allocations/{udaan_alloc_id}/amendment-confirm",
        headers=donor_headers,
        json={"approve": True, "note": "Approved 35"},
    )
    assert amend_conf.status_code == 200
    assert amend_conf.json()["status"] == AllocationStatus.ACCEPTED.value
    assert amend_conf.json()["allocated_quantity"] == 35
    hot_item_obj = next(
        r for r in records if isinstance(r, DonationItem) and r.id == uuid.UUID(hot_item_id)
    )
    assert hot_item_obj.remaining_quantity == 5

    # ACT 4: 6-digit PIN handover verify + 5-stage custody_checkpoints on Sahyog
    sahyog_alloc_obj = next(
        r for r in records if isinstance(r, Allocation) and r.id == uuid.UUID(sahyog_alloc_id)
    )
    sahyog_alloc_obj.handover_pin_hash = hash_handover_pin("654321", PIN_SECRET)

    # DONOR_PREP checkpoint before pickup
    cp_prep = await client.post(
        f"/api/v1/allocations/{sahyog_alloc_id}/custody-checkpoints",
        headers=donor_headers,
        json={
            "stage": CustodyStage.DONOR_PREP.value,
            "temperature_c": 71.0,
            "reading_source": ReadingSource.MANUAL_PROBE.value,
        },
    )
    assert cp_prep.status_code == 201, cp_prep.text

    # PICKUP via 6-digit PIN handover verify
    handover_resp = await client.post(
        f"/api/v1/allocations/{sahyog_alloc_id}/handover-verify",
        headers=sahyog_headers,
        json={
            "handover_pin": "654321",
            "temperature_c": 68.5,
            "reading_source": ReadingSource.MANUAL_PROBE.value,
            "received_quantity": 50,
        },
    )
    assert handover_resp.status_code == 200, handover_resp.text
    assert handover_resp.json()["status"] == AllocationStatus.COLLECTED.value

    # TRANSPORT (LOGGER), HANDOVER (UNAVAILABLE), DISTRIBUTION (MANUAL_PROBE)
    for stage, temp, src in [
        (CustodyStage.TRANSPORT.value, 66.0, ReadingSource.LOGGER.value),
        (CustodyStage.HANDOVER.value, None, ReadingSource.UNAVAILABLE.value),
        (CustodyStage.DISTRIBUTION.value, 62.0, ReadingSource.MANUAL_PROBE.value),
    ]:
        cp_resp = await client.post(
            f"/api/v1/allocations/{sahyog_alloc_id}/custody-checkpoints",
            headers=sahyog_headers,
            json={"stage": stage, "temperature_c": temp, "reading_source": src},
        )
        assert cp_resp.status_code == 201, cp_resp.text

    # SPOILED_IN_TRANSIT excursion on Karuna's allocation
    karuna_alloc_obj = next(
        r for r in records if isinstance(r, Allocation) and r.id == uuid.UUID(karuna_alloc_id)
    )
    karuna_alloc_obj.handover_pin_hash = hash_handover_pin("112233", PIN_SECRET)
    await client.post(
        f"/api/v1/allocations/{karuna_alloc_id}/handover-verify",
        headers=karuna_headers,
        json={
            "handover_pin": "112233",
            "temperature_c": 67.0,
            "reading_source": "MANUAL_PROBE",
            "received_quantity": 30,
        },
    )
    excursion_resp = await client.post(
        f"/api/v1/allocations/{karuna_alloc_id}/custody-checkpoints",
        headers=karuna_headers,
        json={
            "stage": CustodyStage.TRANSPORT.value,
            "temperature_c": 44.0,
            "reading_source": "LOGGER",
        },
    )
    assert excursion_resp.status_code == 201
    assert karuna_alloc_obj.status == AllocationStatus.SPOILED_IN_TRANSIT
    assert any(
        isinstance(r, OperationalException) and r.resource_id == karuna_alloc_obj.id
        for r in records
    )

    # ACT 5: distribution-report cap enforcement (distributed + unaccounted <= received)
    over_report = await client.post(
        f"/api/v1/allocations/{sahyog_alloc_id}/distribution-report",
        headers=sahyog_headers,
        json={
            "distributed_quantity": 45,
            "unaccounted_quantity": 10,
            "disposition_code": "DISTRIBUTED_TO_BENEFICIARIES",
            "distribution_location": "Sahyog Shelter Hall",
            "distributed_at": NOW.isoformat(),
        },
    )
    assert over_report.status_code == 422
    assert over_report.json()["error"]["code"] == "DISTRIBUTION_EXCEEDS_RECEIVED"

    valid_report = await client.post(
        f"/api/v1/allocations/{sahyog_alloc_id}/distribution-report",
        headers=sahyog_headers,
        json={
            "distributed_quantity": 48,
            "unaccounted_quantity": 2,
            "disposition_code": "DISTRIBUTED_TO_BENEFICIARIES",
            "distribution_location": "Sahyog Shelter Hall",
            "distributed_at": NOW.isoformat(),
        },
    )
    assert valid_report.status_code == 201, valid_report.text
    assert valid_report.json()["review_status"] == "SUBMITTED"
