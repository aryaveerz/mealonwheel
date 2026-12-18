"""Integration tests for Phase 2: Uploads, Locations, NGO/Fridge Capacity, and Admin."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import DEMO_ROLE_DEFAULT_IDS
from app.main import create_app
from app.models.core import Ngo, NgoCapacityWindow, NgoMembership, Profile
from app.models.enums import (
    AccountStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    VerificationStatus,
)


class Phase2FakeSession:
    """Minimal async session stub supporting Phase 2 read/write integration tests."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records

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
        sql_norm = str(stmt.compile(compile_kwargs={"literal_binds": True})).replace("-", "")
        for rec in self._records:
            if isinstance(rec, entity):
                if entity is Profile and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoMembership and rec.user_id.hex in sql_norm:
                    return rec
                if entity is Ngo and rec.id.hex in sql_norm:
                    return rec
                if entity is NgoCapacityWindow and rec.ngo_id.hex in sql_norm:
                    return rec
        return None

    async def scalars(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        items = [r for r in self._records if isinstance(r, entity)]

        class _Result:
            def all(self) -> list[Any]:
                return items

        return _Result()


@pytest.fixture
async def phase2_client(
    tmp_path: Path,
) -> AsyncGenerator[tuple[httpx.AsyncClient, uuid.UUID], None]:
    rate_limiter.reset()
    ngo_user_id = DEMO_ROLE_DEFAULT_IDS["NGO"]
    admin_id = DEMO_ROLE_DEFAULT_IDS["ADMIN"]
    donor_id = DEMO_ROLE_DEFAULT_IDS["DONOR"]
    ngo_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa5")

    records: list[Any] = [
        Profile(
            id=donor_id,
            display_name="Demo Donor",
            primary_role=PrimaryRole.DONOR,
            account_status=AccountStatus.ACTIVE,
        ),
        Profile(
            id=ngo_user_id,
            display_name="Fridge Operator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
        ),
        Profile(
            id=admin_id,
            display_name="Ops Admin",
            primary_role=PrimaryRole.ADMIN,
            account_status=AccountStatus.ACTIVE,
        ),
        Ngo(
            id=ngo_id,
            legal_name="Jaipur Central Community Fridge",
            display_name="Jaipur Central Community Fridge",
            recipient_type=RecipientType.COMMUNITY_FRIDGE,
            verification_status=VerificationStatus.PENDING,
            operational_status=OperationalStatus.ACTIVE,
            food_categories_accepted=["CHILLED_DESSERT"],
            storage_capability={"cold_storage": True, "hot_holding": False},
            last_availability_updated_at=datetime.now(UTC),
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            user_id=ngo_user_id,
            membership_status=MembershipStatus.ACTIVE,
        ),
    ]

    settings = Settings(
        app_env="test",
        demo_mode=True,
        local_storage_dir=str(tmp_path),
        storage_signing_secret="phase2-integration-secret",
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    async def _fake_db() -> AsyncGenerator[Phase2FakeSession, None]:
        yield Phase2FakeSession(records)

    app.dependency_overrides[get_db] = _fake_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, ngo_id


@pytest.mark.asyncio
async def test_signed_upload_flow_and_mime_rejection(
    phase2_client: tuple[httpx.AsyncClient, uuid.UUID],
) -> None:
    """Signed upload rejects executables and stores valid PDFs via signed PUT."""
    client, _ = phase2_client
    bad_resp = await client.post(
        "/api/v1/uploads/signed-url",
        headers={"X-Demo-Role": "NGO"},
        json={
            "bucket": "ngo-verification",
            "filename": "payload.exe",
            "content_type": "application/x-msdownload",
            "size_bytes": 1024,
        },
    )
    assert bad_resp.status_code == 422

    ok_resp = await client.post(
        "/api/v1/uploads/signed-url",
        headers={"X-Demo-Role": "NGO"},
        json={
            "bucket": "ngo-verification",
            "filename": "trust_reg.pdf",
            "content_type": "application/pdf",
            "size_bytes": 12,
        },
    )
    assert ok_resp.status_code == 200
    upload_url = ok_resp.json()["upload_url"]
    rel_url = upload_url.replace("http://localhost:8000", "")
    put_resp = await client.put(rel_url, content=b"%PDF-1.4-ok")
    assert put_resp.status_code == 200
    assert put_resp.json()["status"] == "stored"


@pytest.mark.asyncio
async def test_admin_verification_decision_and_rbac_guard(
    phase2_client: tuple[httpx.AsyncClient, uuid.UUID],
) -> None:
    """Only ADMIN can approve an NGO/Community Fridge; NGO_MEMBER receives 403."""
    client, ngo_id = phase2_client
    forbidden = await client.post(
        f"/api/v1/admin/ngos/{ngo_id}/decision",
        headers={"X-Demo-Role": "NGO"},
        json={"decision": "VERIFIED", "reason_code": "SELF_APPROVE"},
    )
    assert forbidden.status_code == 403

    approved = await client.post(
        f"/api/v1/admin/ngos/{ngo_id}/decision",
        headers={"X-Demo-Role": "ADMIN"},
        json={"decision": "VERIFIED", "reason_code": "DOCS_VERIFIED"},
    )
    assert approved.status_code == 200
    assert approved.json()["verification_status"] == "VERIFIED"


@pytest.mark.asyncio
async def test_live_capacity_update_updates_freshness_timestamp(
    phase2_client: tuple[httpx.AsyncClient, uuid.UUID],
) -> None:
    """PUT /api/v1/ngos/me/capacity updates demand, capacity, and freshness timestamp."""
    client, ngo_id = phase2_client
    resp = await client.put(
        "/api/v1/ngos/me/capacity",
        headers={"X-Demo-Role": "NGO"},
        json={
            "unit_code": "SERVINGS",
            "current_demand": 60,
            "available_intake_capacity": 60,
            "minimum_quantity": 20,
            "partial_acceptance_allowed": True,
            "window_start": "2026-12-17T18:00:00Z",
            "window_end": "2026-12-17T23:00:00Z",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ngo_id"] == str(ngo_id)
    assert body["remaining_capacity"] == 60
    assert body["last_availability_updated_at"] is not None
