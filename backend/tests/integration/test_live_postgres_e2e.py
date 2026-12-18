"""Live PostgreSQL 16 integration and SELECT ... FOR UPDATE concurrency tests."""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import AsyncGenerator

import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.core import Allocation
from app.scripts.seed_synthetic import SEED_IDS, seed_database
from app.services.allocation import hash_handover_pin
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.mark.asyncio
async def test_live_postgres_full_rf_demo_0001_and_for_update_concurrency() -> None:
    """Exercise real PostgreSQL 16 migrations, seed, matching, split, custody, and Admin APIs."""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with factory() as seed_db:
            seeded = await seed_database(seed_db, reset=True)
            assert seeded == 49

        rate_limiter.reset()
        test_settings = Settings(
            app_env="test",
            demo_mode=True,
            database_url=settings.database_url,
            routing_provider="haversine",
        )
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: test_settings

        async def _live_db() -> AsyncGenerator[AsyncSession, None]:
            async with factory() as session:
                yield session

        app.dependency_overrides[get_db] = _live_db
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Health & Bootstrap
            h = await client.get("/health")
            assert h.status_code == 200
            assert h.json()["database"] == "ok"

            me = await client.get("/api/v1/me", headers={"X-Demo-Role": "DONOR"})
            assert me.status_code == 200
            assert me.json()["donor_profile"]["donor_type"] == "CORPORATE_CAFETERIA"

            # 2. Fetch donation items and matching candidates on seeded RF-DEMO-0001
            don_resp = await client.get(
                f"/api/v1/donations/{SEED_IDS['demo_donation']}",
                headers={"X-Demo-Role": "DONOR"},
            )
            assert don_resp.status_code == 200
            items_list = don_resp.json()["items"]
            assert len(items_list) == 3

            rice_item = next(i for i in items_list if i["name"] == "Vegetable Rice")
            dal_item = next(i for i in items_list if i["name"] == "Dal Tadka")
            dessert_item = next(i for i in items_list if i["name"] == "Chilled Dessert Trays")

            cand_rice_resp = await client.post(
                f"/api/v1/donations/{SEED_IDS['demo_donation']}/matching-candidates",
                headers={"X-Demo-Role": "DONOR"},
                json={"donation_item_id": rice_item["id"], "include_ineligible": True},
            )
            assert cand_rice_resp.status_code == 200
            rice_cands = {c["ngo_id"]: c for c in cand_rice_resp.json()["candidates"]}
            nav_id = str(SEED_IDS["navjeevan_ngo"])
            assert nav_id not in rice_cands or rice_cands[nav_id]["eligible"] is False
            assert rice_cands[str(SEED_IDS["fridge_ngo"])]["eligible"] is False
            assert rice_cands[str(SEED_IDS["asha_ngo"])]["eligible"] is False
            assert rice_cands[str(SEED_IDS["sahyog_ngo"])]["eligible"] is True

            cand_des_resp = await client.post(
                f"/api/v1/donations/{SEED_IDS['demo_donation']}/matching-candidates",
                headers={"X-Demo-Role": "DONOR"},
                json={"donation_item_id": dessert_item["id"]},
            )
            assert cand_des_resp.status_code == 200
            dessert_cands = {c["ngo_id"]: c for c in cand_des_resp.json()["candidates"]}
            assert dessert_cands[str(SEED_IDS["fridge_ngo"])]["eligible"] is True

            # 3. Atomic split allocation via real SELECT ... FOR UPDATE on Postgres 16
            sahyog_win = rice_cands[str(SEED_IDS["sahyog_ngo"])]["capacity_window_id"]
            seva_win = rice_cands[str(SEED_IDS["seva_ngo"])]["capacity_window_id"]
            fridge_win = dessert_cands[str(SEED_IDS["fridge_ngo"])]["capacity_window_id"]

            alloc_resp = await client.post(
                f"/api/v1/donations/{SEED_IDS['demo_donation']}/allocations",
                headers={"X-Demo-Role": "DONOR", "Idempotency-Key": str(uuid.uuid4())},
                json={
                    "splits": [
                        {
                            "donation_item_id": rice_item["id"],
                            "ngo_id": str(SEED_IDS["sahyog_ngo"]),
                            "capacity_window_id": sahyog_win,
                            "unit_code": "SERVINGS",
                            "allocated_quantity": 100,
                        },
                        {
                            "donation_item_id": rice_item["id"],
                            "ngo_id": str(SEED_IDS["seva_ngo"]),
                            "capacity_window_id": seva_win,
                            "unit_code": "SERVINGS",
                            "allocated_quantity": 50,
                        },
                        {
                            "donation_item_id": dessert_item["id"],
                            "ngo_id": str(SEED_IDS["fridge_ngo"]),
                            "capacity_window_id": fridge_win,
                            "unit_code": "SERVINGS",
                            "allocated_quantity": 50,
                        },
                    ]
                },
            )
            assert alloc_resp.status_code == 201
            allocs = alloc_resp.json()
            assert len(allocs) == 3

            # 4. Concurrent oversell race on remaining Dal Tadka (100 servings) across 3 tasks
            karuna_win = rice_cands[str(SEED_IDS["karuna_ngo"])]["capacity_window_id"]

            async def _race_dal() -> int:
                r = await client.post(
                    f"/api/v1/donations/{SEED_IDS['demo_donation']}/allocations",
                    headers={"X-Demo-Role": "DONOR", "Idempotency-Key": str(uuid.uuid4())},
                    json={
                        "splits": [
                            {
                                "donation_item_id": dal_item["id"],
                                "ngo_id": str(SEED_IDS["karuna_ngo"]),
                                "capacity_window_id": karuna_win,
                                "unit_code": "SERVINGS",
                                "allocated_quantity": 60,
                            }
                        ]
                    },
                )
                return r.status_code

            race_codes = await asyncio.gather(_race_dal(), _race_dal(), _race_dal())
            assert sorted(race_codes) == [201, 409, 409]

            # 5. Sahyog accepts, verifies PIN, logs 5-stage custody, submits report
            sahyog_alloc = next(
                a for a in allocs if a["ngo_id"] == str(SEED_IDS["sahyog_ngo"])
            )
            acc = await client.post(
                f"/api/v1/allocations/{sahyog_alloc['id']}/accept",
                headers={
                    "X-Demo-User-Id": str(SEED_IDS["sahyog_user"]),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
            )
            assert acc.status_code == 200

            async with factory() as pin_db:
                alloc_row = await pin_db.get(Allocation, uuid.UUID(sahyog_alloc["id"]))
                assert alloc_row is not None
                alloc_row.handover_pin_hash = hash_handover_pin(
                    "654321",
                    test_settings.handover_pin_hmac_secret,
                )
                await pin_db.commit()

            hv = await client.post(
                f"/api/v1/allocations/{sahyog_alloc['id']}/handover-verify",
                headers={
                    "X-Demo-User-Id": str(SEED_IDS["sahyog_user"]),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
                json={
                    "handover_pin": "654321",
                    "temperature_c": 67.5,
                    "reading_source": "MANUAL_PROBE",
                },
            )
            assert hv.status_code == 200
            assert hv.json()["status"] == "COLLECTED"

            cp_h = await client.post(
                f"/api/v1/allocations/{sahyog_alloc['id']}/custody-checkpoints",
                headers={
                    "X-Demo-User-Id": str(SEED_IDS["sahyog_user"]),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
                json={
                    "stage": "HANDOVER",
                    "temperature_c": 65.0,
                    "reading_source": "MANUAL_PROBE",
                    "received_quantity": 100,
                },
            )
            assert cp_h.status_code == 201

            rep = await client.post(
                f"/api/v1/allocations/{sahyog_alloc['id']}/distribution-report",
                headers={
                    "X-Demo-User-Id": str(SEED_IDS["sahyog_user"]),
                    "Idempotency-Key": str(uuid.uuid4()),
                },
                json={
                    "distributed_quantity": 100,
                    "unaccounted_quantity": 0,
                    "distribution_location": "Malviya Nagar Shelter Hall",
                    "distributed_at": "2026-12-18T00:00:00Z",
                },
            )
            assert rep.status_code == 201

            # 6. Admin overview against live Postgres 16
            ov = await client.get("/api/v1/admin/overview", headers={"X-Demo-Role": "ADMIN"})
            assert ov.status_code == 200
            assert ov.json()["total_donations"] == 1
            assert ov.json()["open_exceptions"] == 1
    finally:
        await engine.dispose()
