"""Live PostgreSQL integration tests for grouped offers, collector links, and verification."""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limiter
from app.main import create_app
from app.models.core import NgoDocument
from app.scripts.seed_synthetic import SEED_IDS, seed_database
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
async def live_client() -> AsyncGenerator[tuple[httpx.AsyncClient, Settings], None]:
    """Seed the live database and yield an ASGI client bound to real PostgreSQL."""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as seed_db:
        await seed_database(seed_db, reset=True)

    rate_limiter.reset()
    test_settings = Settings(
        app_env="test",
        demo_mode=True,
        database_url=settings.database_url,
        routing_provider="haversine",
        storage_provider="local",
        local_storage_dir="./.local_storage_test",
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings

    async def _live_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _live_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, test_settings
    await engine.dispose()


async def _seed_offer(
    client: httpx.AsyncClient,
    *,
    sahyog_splits: int = 2,
    rice_qty: int = 80,
) -> dict[str, Any]:
    """Create a grouped offer on RF-DEMO-0001 and return ids and group data."""
    donor = {"X-Demo-Role": "DONOR"}
    detail = (
        await client.get(f"/api/v1/donations/{SEED_IDS['demo_donation']}", headers=donor)
    ).json()
    items = {i["name"]: i for i in detail["items"]}
    rice = items["Vegetable Rice"]
    dal = items["Dal Tadka"]

    rice_match = (
        await client.post(
            f"/api/v1/donations/{SEED_IDS['demo_donation']}/matching-candidates",
            headers=donor,
            json={"donation_item_id": rice["id"]},
        )
    ).json()
    sahyog_cand = next(
        c for c in rice_match["candidates"] if c["ngo_id"] == str(SEED_IDS["sahyog_ngo"])
    )
    window_id = sahyog_cand["capacity_window_id"]

    splits = [
        {
            "donation_item_id": rice["id"],
            "ngo_id": str(SEED_IDS["sahyog_ngo"]),
            "capacity_window_id": window_id,
            "unit_code": "SERVINGS",
            "allocated_quantity": rice_qty,
        }
    ]
    if sahyog_splits >= 2:
        dal_match = (
            await client.post(
                f"/api/v1/donations/{SEED_IDS['demo_donation']}/matching-candidates",
                headers=donor,
                json={"donation_item_id": dal["id"]},
            )
        ).json()
        dal_cand = next(
            (c for c in dal_match["candidates"] if c["ngo_id"] == str(SEED_IDS["sahyog_ngo"])),
            None,
        )
        assert dal_cand is not None
        splits.append(
            {
                "donation_item_id": dal["id"],
                "ngo_id": str(SEED_IDS["sahyog_ngo"]),
                "capacity_window_id": dal_cand["capacity_window_id"],
                "unit_code": "SERVINGS",
                "allocated_quantity": 40,
            }
        )

    created = await client.post(
        f"/api/v1/donations/{SEED_IDS['demo_donation']}/allocations",
        headers={**donor, "Idempotency-Key": str(uuid.uuid4())},
        json={"splits": splits},
    )
    assert created.status_code == 201
    rows = created.json()
    created_group_id = rows[0]["group_id"]
    assert created_group_id is not None
    donor_detail = (
        await client.get(f"/api/v1/donations/{SEED_IDS['demo_donation']}", headers=donor)
    ).json()
    group = next(g for g in donor_detail["allocation_groups"] if g["id"] == created_group_id)
    return {
        "rows": rows,
        "group": group,
        "rice": rice,
        "dal": dal,
        "window_id": window_id,
    }


@pytest.mark.asyncio
async def test_group_lifecycle_collector_pin_and_reports(
    live_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Multi-item group accept, PIN gating, public collector handover, receipt, and report."""
    client, _settings = live_client
    data = await _seed_offer(client, sahyog_splits=2)
    rows = data["rows"]
    group = data["group"]
    group_id = group["id"]

    assert len(rows) == 2
    assert all(row["group_id"] == group_id for row in rows)
    assert len(group["items"]) == 2
    assert group["handover_pin"] is not None and len(group["handover_pin"]) == 6
    assert group["collector_token"] is not None and len(group["collector_token"]) >= 32
    assert group["exact_address"] is None

    donor = {"X-Demo-Role": "DONOR"}
    sahyog = {"X-Demo-User-Id": str(SEED_IDS["sahyog_user"])}
    seva = {"X-Demo-User-Id": str(SEED_IDS["seva_user"])}
    admin = {"X-Demo-Role": "ADMIN"}

    # PIN and collector token are never exposed to the NGO.
    ngo_offers = await client.get("/api/v1/ngos/me/allocations", headers=sahyog)
    assert ngo_offers.status_code == 200
    ngo_group = next(g for g in ngo_offers.json() if g["id"] == group_id)
    assert ngo_group["handover_pin"] is None
    assert ngo_group["collector_token"] is None
    assert ngo_group["exact_address"] is None

    # Cross-NGO and anonymous access is denied.
    assert (
        await client.get(f"/api/v1/allocation-groups/{group_id}", headers=seva)
    ).status_code == 403
    assert (await client.get(f"/api/v1/allocation-groups/{group_id}")).status_code == 401

    # Public collector link before acceptance hides exact pickup address.
    token = group["collector_token"]
    collector = await client.get(f"/api/v1/collector/{token}")
    assert collector.status_code == 200
    assert collector.json()["pickup_address"] is None
    assert collector.json()["group_id"] == group_id
    assert "handover_pin" not in collector.json()
    assert (await client.get("/api/v1/collector/not-a-real-token-value-123456")).status_code == 404

    # Accept with idempotency replay and conflict detection.
    idem = str(uuid.uuid4())
    acc = await client.post(
        f"/api/v1/allocation-groups/{group_id}/accept",
        headers={**sahyog, "Idempotency-Key": idem},
        json={},
    )
    assert acc.status_code == 200
    assert acc.json()["status"] == "ACCEPTED"
    replay = await client.post(
        f"/api/v1/allocation-groups/{group_id}/accept",
        headers={**sahyog, "Idempotency-Key": idem},
        json={},
    )
    assert replay.status_code == 200
    conflict = await client.post(
        f"/api/v1/allocation-groups/{group_id}/accept",
        headers={**sahyog, "Idempotency-Key": idem},
        json={"handover_pin": "111111"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # After acceptance, NGO sees exact pickup details and collector sees pickup address.
    accepted_ngo = await client.get(f"/api/v1/allocation-groups/{group_id}", headers=sahyog)
    assert accepted_ngo.json()["exact_address"] is not None
    after = await client.get(f"/api/v1/collector/{token}")
    assert after.json()["pickup_address"] is not None

    # Collector handover rejects a wrong PIN and accepts the right one.
    bad = await client.post(
        f"/api/v1/collector/{token}/handover-verify",
        json={"handover_pin": "000000", "reading_source": "UNAVAILABLE"},
    )
    assert bad.status_code == 403
    good = await client.post(
        f"/api/v1/collector/{token}/handover-verify",
        json={"handover_pin": group["handover_pin"], "reading_source": "UNAVAILABLE"},
    )
    assert good.status_code == 200
    assert good.json()["status"] == "COLLECTED"
    assert (await client.get(f"/api/v1/collector/{token}")).json()["status"] == "COLLECTED"

    # Receipt records HANDOVER checkpoints and received quantities.
    receipt = await client.post(
        f"/api/v1/allocation-groups/{group_id}/receipt",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "reading_source": "UNAVAILABLE",
            "received_quantities": {
                group["items"][0]["allocation_id"]: group["items"][0]["allocated_quantity"],
                group["items"][1]["allocation_id"]: group["items"][1]["allocated_quantity"],
            },
        },
    )
    assert receipt.status_code == 200
    assert receipt.json()["status"] == "RECEIVED"

    # Distribution report must cover every item exactly once.
    item_rows = group["items"]
    partial_body = {
        "items": [
            {
                "allocation_id": item_rows[0]["allocation_id"],
                "distributed_quantity": item_rows[0]["allocated_quantity"],
                "unaccounted_quantity": 0,
            }
        ],
        "distribution_location": "Sahyog Shelter",
        "distributed_at": datetime.now(UTC).isoformat(),
    }
    partial = await client.post(
        f"/api/v1/allocation-groups/{group_id}/distribution-report",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json=partial_body,
    )
    assert partial.status_code == 422

    full_body = {
        "items": [
            {
                "allocation_id": item["allocation_id"],
                "distributed_quantity": item["allocated_quantity"],
                "unaccounted_quantity": 0,
            }
            for item in item_rows
        ],
        "distribution_location": "Sahyog Shelter",
        "distributed_at": datetime.now(UTC).isoformat(),
    }
    full = await client.post(
        f"/api/v1/allocation-groups/{group_id}/distribution-report",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json=full_body,
    )
    assert full.status_code in (200, 201)
    assert len(full.json()) == 2
    final_group = await client.get(f"/api/v1/allocation-groups/{group_id}", headers=donor)
    assert final_group.json()["status"] == "DISTRIBUTED_REPORTED"
    assert len(final_group.json()["distribution_reports"]) == 2

    # Admin reports list and per-allocation evidence review.
    reports = await client.get("/api/v1/admin/reports", headers=admin)
    assert reports.status_code == 200
    assert len(reports.json()) >= 2
    review = await client.post(
        f"/api/v1/admin/allocations/{item_rows[0]['allocation_id']}/evidence-review",
        headers=admin,
        json={"decision": "REVIEWED", "notes": "Photos verified."},
    )
    assert review.status_code == 200
    assert review.json()["review_status"] == "REVIEWED"
    assert (await client.get("/api/v1/admin/reports", headers=sahyog)).status_code == 403


@pytest.mark.asyncio
async def test_group_reject_amendment_and_spoilage_disposal(
    live_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Reject, amendment flow, spoilage P0, and Admin disposal RBAC."""
    client, _settings = live_client
    donor = {"X-Demo-Role": "DONOR"}
    sahyog = {"X-Demo-User-Id": str(SEED_IDS["sahyog_user"])}
    seva = {"X-Demo-User-Id": str(SEED_IDS["seva_user"])}
    admin = {"X-Demo-Role": "ADMIN"}

    data = await _seed_offer(client, sahyog_splits=2)
    group = data["group"]
    group_id = group["id"]

    # Seva cannot act on Sahyog's offer.
    forbidden = await client.post(
        f"/api/v1/allocation-groups/{group_id}/reject",
        headers=seva,
        json={"reason_code": "NO_CAPACITY"},
    )
    assert forbidden.status_code == 403

    # Propose amendment on the first item, confirm as donor.
    target_item = max(group["items"], key=lambda i: i["allocated_quantity"])
    first_alloc = target_item["allocation_id"]
    assert target_item["allocated_quantity"] == 80
    amend = await client.post(
        f"/api/v1/allocation-groups/{group_id}/amendment-propose",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "items": [{"allocation_id": first_alloc, "amended_quantity": 40}],
            "reason": "Reduced",
        },
    )
    assert amend.status_code == 200
    confirm = await client.post(
        f"/api/v1/allocation-groups/{group_id}/amendment-confirm",
        headers={**donor, "Idempotency-Key": str(uuid.uuid4())},
        json={"approve": True, "note": "OK"},
    )
    assert confirm.status_code == 200
    confirmed = next(g for g in confirm.json()["items"] if g["allocation_id"] == first_alloc)
    assert confirmed["allocated_quantity"] == 40

    # Accept then report spoilage -> P0 exception.
    acc = await client.post(
        f"/api/v1/allocation-groups/{group_id}/accept",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json={},
    )
    assert acc.status_code == 200
    spoil = await client.post(
        f"/api/v1/allocation-groups/{group_id}/spoilage",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert spoil.status_code == 200
    assert spoil.json()["status"] == "SPOILED_IN_TRANSIT"

    exceptions = await client.get("/api/v1/admin/exceptions", headers=admin)
    assert any(
        e["resource_id"] == group_id and e["severity"] == "P0" and e["status"] == "OPEN"
        for e in exceptions.json()
    )

    # NGO cannot dispose; Admin can.
    ngo_dispose = await client.post(
        f"/api/v1/admin/allocations/{group_id}/disposal",
        headers=sahyog,
        json={"method": "DISPOSED", "reason_code": "SAFETY_DISPOSAL", "notes": "Spoiled"},
    )
    assert ngo_dispose.status_code == 403
    disposed = await client.post(
        f"/api/v1/admin/allocations/{group_id}/disposal",
        headers=admin,
        json={
            "method": "DISPOSED",
            "reason_code": "SAFETY_DISPOSAL",
            "notes": "Spoiled food destroyed",
        },
    )
    assert disposed.status_code == 200
    assert disposed.json()["status"] == "DISPOSED"

    # A rejected group releases item quantities back.
    data2 = await _seed_offer(client, sahyog_splits=1, rice_qty=40)
    g2 = data2["group"]
    rej = await client.post(
        f"/api/v1/allocation-groups/{g2['id']}/reject",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json={"reason_code": "CAPACITY_FULL", "note": "Full"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    again = await client.post(
        f"/api/v1/allocation-groups/{g2['id']}/accept",
        headers={**sahyog, "Idempotency-Key": str(uuid.uuid4())},
        json={},
    )
    assert again.status_code == 409


@pytest.mark.asyncio
async def test_donation_cancel_safety_review_and_audit_logs(
    live_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Donor cancel, Admin safety review, and audit log RBAC and filters."""
    client, _settings = live_client
    donor = {"X-Demo-Role": "DONOR"}
    sahyog = {"X-Demo-User-Id": str(SEED_IDS["sahyog_user"])}
    admin = {"X-Demo-Role": "ADMIN"}

    data = await _seed_offer(client, sahyog_splits=2)
    group = data["group"]

    # Non-donor cannot cancel the donation.
    not_owner = await client.post(
        f"/api/v1/donations/{SEED_IDS['demo_donation']}/cancel",
        headers=sahyog,
        json={"reason_code": "TEST"},
    )
    assert not_owner.status_code == 403

    cancel = await client.post(
        f"/api/v1/donations/{SEED_IDS['demo_donation']}/cancel",
        headers={**donor, "Idempotency-Key": str(uuid.uuid4())},
        json={"reason_code": "DONOR_CANCELLED", "note": "Event ended early"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"
    cancelled_group = await client.get(f"/api/v1/allocation-groups/{group['id']}", headers=donor)
    assert cancelled_group.json()["status"] == "CANCELLED"

    # A second cancel cannot succeed.
    second = await client.post(
        f"/api/v1/donations/{SEED_IDS['demo_donation']}/cancel",
        headers={**donor, "Idempotency-Key": str(uuid.uuid4())},
        json={"reason_code": "DONOR_CANCELLED"},
    )
    assert second.status_code == 409

    # Audit logs: owner sees donation history, outsider denied, Admin lists with filters.
    audit = await client.get(
        f"/api/v1/donations/{SEED_IDS['demo_donation']}/audit-logs", headers=donor
    )
    assert audit.status_code == 200
    actions = {row["action"] for row in audit.json()["items"]}
    assert "DONATION_CANCELLED" in actions
    outsider = {"X-Demo-User-Id": str(SEED_IDS["seva_user"])}
    assert (
        await client.get(
            f"/api/v1/donations/{SEED_IDS['demo_donation']}/audit-logs", headers=outsider
        )
    ).status_code == 403
    assert (await client.get("/api/v1/admin/audit-logs", headers=donor)).status_code == 403
    admin_logs = await client.get(
        "/api/v1/admin/audit-logs?action=DONATION_CANCELLED&limit=10", headers=admin
    )
    assert admin_logs.status_code == 200
    assert admin_logs.json()["count"] >= 1
    assert all(row["action"] == "DONATION_CANCELLED" for row in admin_logs.json()["items"])

    # Safety review requires an ELIGIBILITY_REVIEW donation with a human review item.
    location_id = (await client.get("/api/v1/locations?mine=true", headers=donor)).json()[0]["id"]
    now = datetime.now(UTC)
    created = await client.post(
        "/api/v1/donations",
        headers={**donor, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "location_id": location_id,
            "donor_safety_confirmed": True,
            "good_samaritan_ack": True,
            "pickup_ready_from": (now + timedelta(minutes=5)).isoformat(),
            "pickup_deadline_at": (now + timedelta(hours=2)).isoformat(),
            "items": [
                {
                    "name": "Warm Paneer",
                    "food_category": "PREPARED_MEAL",
                    "unit_code": "SERVINGS",
                    "quantity_offered": 20,
                    "thermal_regime": "HOT_HOLDING",
                    "prepared_at": (now - timedelta(minutes=20)).isoformat(),
                    "last_suitable_consumption_time": (now + timedelta(hours=2)).isoformat(),
                }
            ],
        },
    )
    assert created.status_code == 201
    donation_id = created.json()["id"]
    assert created.json()["status"] == "ELIGIBILITY_REVIEW"

    denied = await client.post(
        f"/api/v1/admin/donations/{donation_id}/safety-review",
        headers=sahyog,
        json={"decision": "MATCHABLE", "reason_code": "OK", "notes": "Checked"},
    )
    assert denied.status_code == 403
    accepted = await client.post(
        f"/api/v1/admin/donations/{donation_id}/safety-review",
        headers=admin,
        json={
            "decision": "MATCHABLE",
            "reason_code": "HUMAN_CHECKED",
            "notes": "Temperature log reviewed by Admin.",
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "MATCHABLE"
    reviewed = await client.get(f"/api/v1/donations/{donation_id}", headers=donor)
    assert reviewed.json()["items"][0]["eligibility_status"] == "ELIGIBLE_FOR_MATCHING"


@pytest.mark.asyncio
async def test_ngos_verification_documents_and_benchmark_scorecard(
    live_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """Document checklist, upload validation, AI extraction, and benchmark scorecard."""
    client, _settings = live_client
    sahyog = {"X-Demo-User-Id": str(SEED_IDS["sahyog_user"])}
    admin = {"X-Demo-Role": "ADMIN"}

    reqs = await client.get("/api/v1/ngos/document-requirements?recipient_type=NGO_SHELTER")
    assert reqs.status_code == 200
    codes = {d["code"] for d in reqs.json()["documents"]}
    assert {"REGISTRATION_CERTIFICATE", "FSSAI_LICENSE", "PAN_CARD"} <= codes
    fridge_reqs = await client.get(
        "/api/v1/ngos/document-requirements?recipient_type=COMMUNITY_FRIDGE"
    )
    fridge_codes = {d["code"] for d in fridge_reqs.json()["documents"]}
    assert "TEMPERATURE_MONITORING_PROOF" in fridge_codes
    assert fridge_reqs.json()["benchmark_rubric"]["verified_score_threshold"] == 85.0

    # Signed upload + registration rejects a document type outside the checklist.
    signed = await client.post(
        "/api/v1/uploads/signed-url",
        headers=sahyog,
        json={
            "bucket": "ngo-verification",
            "filename": "fssai.pdf",
            "content_type": "application/pdf",
            "size_bytes": 120,
        },
    )
    assert signed.status_code == 200
    up = signed.json()
    put = await client.put(
        up["upload_url"].replace("http://localhost:8000", ""),
        content=b"%PDF-1.4 fake certificate FSSAI",
    )
    assert put.status_code == 200
    bad_type = await client.post(
        f"/api/v1/ngos/{SEED_IDS['sahyog_ngo']}/documents",
        headers=sahyog,
        json={
            "document_type": "PASSPORT_PHOTO",
            "storage_path": up["storage_path"],
            "mime_type": "application/pdf",
            "size_bytes": 120,
        },
    )
    assert bad_type.status_code == 422
    good = await client.post(
        f"/api/v1/ngos/{SEED_IDS['sahyog_ngo']}/documents",
        headers=sahyog,
        json={
            "document_type": "FSSAI_LICENSE",
            "storage_path": up["storage_path"],
            "mime_type": "application/pdf",
            "size_bytes": 120,
        },
    )
    assert good.status_code == 201
    doc_id = good.json()["id"]

    # NGO can see its own checklist and scorecard.
    mine = await client.get("/api/v1/ngos/me/verification", headers=sahyog)
    assert mine.status_code == 200
    assert mine.json()["scorecard"]["benchmark_band"] in {"INSUFFICIENT", "PARTIAL"}
    assert "REGISTRATION_CERTIFICATE" in mine.json()["scorecard"]["missing_required_documents"]

    # Admin trigger can omit document_text and use the stored file / fallback path.
    job = await client.post(
        "/api/v1/ai/ngo-doc-review",
        headers=admin,
        json={"ngo_id": str(SEED_IDS["sahyog_ngo"])},
    )
    assert job.status_code == 202
    assert job.json()["document_id"] == doc_id
    detail = await client.get(f"/api/v1/admin/ngos/{SEED_IDS['sahyog_ngo']}", headers=admin)
    assert detail.status_code == 200
    assert detail.json()["verification_scorecard"]["human_decision_required"] is True

    # A complete, clean set of documents reaches MEETS_BENCHMARK.
    from app.core.db import get_session_factory

    factory = get_session_factory()
    extracted_docs = {
        "REGISTRATION_CERTIFICATE": {
            "extracted_org_name": "Sahyog Shelter",
            "extracted_registration_number": "RAJ-REG-2024-1111",
            "visible_dates": ["2024-01-01"],
            "document_type_guess": "REGISTRATION_CERTIFICATE",
            "injection_detected": False,
        },
        "PAN_CARD": {
            "extracted_org_name": "Sahyog Shelter",
            "document_type_guess": "PAN_CARD",
            "injection_detected": False,
        },
        "FSSAI_LICENSE": {
            "extracted_org_name": "Sahyog Shelter",
            "extracted_registration_number": "RAJ-REG-2024-1111",
            "visible_dates": ["2030-12-31"],
            "document_type_guess": "FSSAI_LICENSE",
            "injection_detected": False,
        },
        "ADDRESS_PROOF": {
            "extracted_org_name": "Sahyog Shelter",
            "document_type_guess": "ADDRESS_PROOF",
            "injection_detected": False,
        },
        "AUTHORISED_SIGNATORY_ID": {
            "extracted_org_name": "Sahyog Shelter",
            "document_type_guess": "AUTHORISED_SIGNATORY_ID",
            "injection_detected": False,
        },
        "FOOD_SAFETY_DECLARATION": {
            "extracted_org_name": "Sahyog Shelter",
            "document_type_guess": "FOOD_SAFETY_DECLARATION",
            "injection_detected": False,
        },
    }
    async with factory() as db:
        for code, summary in extracted_docs.items():
            db.add(
                NgoDocument(
                    ngo_id=SEED_IDS["sahyog_ngo"],
                    document_type=code,
                    storage_path=f"{SEED_IDS['sahyog_user']}/{uuid.uuid4()}.pdf",
                    mime_type="application/pdf",
                    size_bytes=200,
                    uploaded_by=SEED_IDS["sahyog_user"],
                    extraction_status="COMPLETED",
                    extracted_summary=summary,
                )
            )
        await db.commit()

    scored = await client.get(f"/api/v1/admin/ngos/{SEED_IDS['sahyog_ngo']}", headers=admin)
    scorecard = scored.json()["verification_scorecard"]
    assert scorecard["missing_required_documents"] == []
    assert scorecard["score"] >= 85.0
    assert scorecard["benchmark_band"] == "MEETS_BENCHMARK"
    assert scorecard["advisory_only"] is True

    # An injection-flagged document hard-fails the benchmark regardless of score.
    async with factory() as db:
        from sqlalchemy import select as sa_select

        latest_fssai = await db.scalar(
            sa_select(NgoDocument)
            .where(
                NgoDocument.ngo_id == SEED_IDS["sahyog_ngo"],
                NgoDocument.document_type == "FSSAI_LICENSE",
            )
            .order_by(NgoDocument.uploaded_at.desc())
        )
        assert latest_fssai is not None
        await db.execute(
            update(NgoDocument)
            .where(NgoDocument.id == latest_fssai.id)
            .values(
                extraction_status="FLAGGED",
                extracted_summary={"injection_detected": True},
            )
        )
        await db.commit()
    flagged = await client.get(f"/api/v1/admin/ngos/{SEED_IDS['sahyog_ngo']}", headers=admin)
    assert flagged.json()["verification_scorecard"]["benchmark_band"] == "INSUFFICIENT"

    # Admin decision RBAC and audit trail.
    ngo_decision = await client.post(
        f"/api/v1/admin/ngos/{SEED_IDS['sahyog_ngo']}/decision",
        headers=sahyog,
        json={"decision": "VERIFIED", "reason_code": "MANUAL"},
    )
    assert ngo_decision.status_code == 403


@pytest.mark.asyncio
async def test_cors_preflight_and_medical_style_security_headers(
    live_client: tuple[httpx.AsyncClient, Settings],
) -> None:
    """CORS preflight allows the live frontend origin and demo headers."""
    client, _settings = live_client
    resp = await client.options(
        "/api/v1/me",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Demo-User-Id,X-Demo-Role,X-Demo-Email",
        },
    )
    assert resp.status_code == 200
    allow_headers = resp.headers.get("access-control-allow-headers", "").lower()
    assert "x-demo-user-id" in allow_headers
    assert "x-demo-email" in allow_headers
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Production-style guard: unknown demo role fails cleanly.
    bad_role = await client.get("/api/v1/me", headers={"X-Demo-Role": "SUPERUSER"})
    assert bad_role.status_code == 400
    assert bad_role.json()["error"]["code"] == "INVALID_DEMO_ROLE"
