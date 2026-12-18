"""Integration tests for Phase 1 /health, /api/v1/me, auth status guards, and DEMO_MODE."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import jwt
import pytest
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import DEMO_ROLE_DEFAULT_IDS
from app.main import create_app
from app.models.core import DonorProfile, Ngo, NgoMembership, Profile
from app.models.enums import (
    AccountStatus,
    DonorType,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    VerificationStatus,
)


class FakeAsyncSession:
    """Minimal async session stub supporting scalar() and execute() for Phase 1 API tests."""

    def __init__(self, records: list[Any]) -> None:
        self._records = records

    async def execute(self, _stmt: Any) -> Any:
        return self

    async def scalar(self, stmt: Any) -> Any:
        entity = stmt.column_descriptions[0]["entity"]
        sql_norm = str(stmt.compile(compile_kwargs={"literal_binds": True})).replace("-", "")
        for rec in self._records:
            if isinstance(rec, entity):
                if entity is Profile and rec.id.hex in sql_norm:
                    return rec
                if entity is DonorProfile and rec.user_id.hex in sql_norm:
                    return rec
                if entity is NgoMembership and rec.user_id.hex in sql_norm:
                    return rec
                if entity is Ngo and rec.id.hex in sql_norm:
                    return rec
        return None


@pytest.fixture
def test_fixtures() -> dict[str, Any]:
    donor_id = DEMO_ROLE_DEFAULT_IDS["DONOR"]
    ngo_user_id = DEMO_ROLE_DEFAULT_IDS["NGO"]
    fridge_user_id = DEMO_ROLE_DEFAULT_IDS["FRIDGE"]
    suspended_id = uuid.UUID("99999999-9999-9999-9999-999999999901")
    revoked_ngo_user_id = uuid.UUID("99999999-9999-9999-9999-999999999902")
    ngo_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1")
    fridge_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa5")

    records = [
        Profile(
            id=donor_id,
            display_name="Demo Convention Centre",
            primary_role=PrimaryRole.DONOR,
            account_status=AccountStatus.ACTIVE,
            email="donor@mealonwheel.test",
        ),
        DonorProfile(
            id=uuid.uuid4(),
            user_id=donor_id,
            donor_type=DonorType.CORPORATE_CAFETERIA,
            business_name="Demo Convention Centre",
            business_type="BANQUET",
        ),
        Profile(
            id=ngo_user_id,
            display_name="Sahyog Coordinator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="sahyog@mealonwheel.test",
        ),
        Ngo(
            id=ngo_id,
            legal_name="Sahyog Shelter Trust",
            display_name="Sahyog Shelter",
            recipient_type=RecipientType.NGO_SHELTER,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            user_id=ngo_user_id,
            membership_status=MembershipStatus.ACTIVE,
        ),
        Profile(
            id=fridge_user_id,
            display_name="Fridge Operator",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="fridge@mealonwheel.test",
        ),
        Ngo(
            id=fridge_id,
            legal_name="Jaipur Central Community Fridge",
            display_name="Jaipur Central Community Fridge",
            recipient_type=RecipientType.COMMUNITY_FRIDGE,
            verification_status=VerificationStatus.VERIFIED,
            operational_status=OperationalStatus.ACTIVE,
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=fridge_id,
            user_id=fridge_user_id,
            membership_status=MembershipStatus.ACTIVE,
        ),
        Profile(
            id=suspended_id,
            display_name="Suspended User",
            primary_role=PrimaryRole.DONOR,
            account_status=AccountStatus.SUSPENDED,
            email="suspended@mealonwheel.test",
        ),
        Profile(
            id=revoked_ngo_user_id,
            display_name="Revoked NGO Member",
            primary_role=PrimaryRole.NGO_MEMBER,
            account_status=AccountStatus.ACTIVE,
            email="revoked@mealonwheel.test",
        ),
        NgoMembership(
            id=uuid.uuid4(),
            ngo_id=ngo_id,
            user_id=revoked_ngo_user_id,
            membership_status=MembershipStatus.REVOKED,
        ),
    ]
    return {
        "records": records,
        "suspended_id": suspended_id,
        "revoked_ngo_user_id": revoked_ngo_user_id,
        "jwt_secret": "integration-test-jwt-secret-32-bytes-long",
    }


@pytest.fixture
async def client(test_fixtures: dict[str, Any]) -> AsyncGenerator[httpx.AsyncClient, None]:
    rate_limiter.reset()
    settings = Settings(
        app_env="test",
        demo_mode=True,
        supabase_jwt_secret_or_jwks_url=test_fixtures["jwt_secret"],
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings

    async def _fake_db() -> AsyncGenerator[FakeAsyncSession, None]:
        yield FakeAsyncSession(test_fixtures["records"])

    app.dependency_overrides[get_db] = _fake_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


@pytest.mark.asyncio
async def test_health_endpoint(client: httpx.AsyncClient) -> None:
    """GET /health returns 200 OK with database connectivity status."""
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert "X-Request-Id" in resp.headers


@pytest.mark.asyncio
async def test_me_requires_authentication(client: httpx.AsyncClient) -> None:
    """GET /api/v1/me rejects unauthenticated requests with 401."""
    resp = await client.get("/api/v1/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


@pytest.mark.asyncio
async def test_me_demo_mode_donor_and_community_fridge(client: httpx.AsyncClient) -> None:
    """DEMO_MODE resolves Donor (CORPORATE_CAFETERIA) and Community Fridge contexts cleanly."""
    donor_resp = await client.get("/api/v1/me", headers={"X-Demo-Role": "DONOR"})
    assert donor_resp.status_code == 200
    donor_data = donor_resp.json()
    assert donor_data["primary_role"] == "DONOR"
    assert donor_data["donor_profile"]["donor_type"] == "CORPORATE_CAFETERIA"

    fridge_resp = await client.get("/api/v1/me", headers={"X-Demo-Role": "FRIDGE"})
    assert fridge_resp.status_code == 200
    fridge_data = fridge_resp.json()
    assert fridge_data["ngo"]["recipient_type"] == "COMMUNITY_FRIDGE"


@pytest.mark.asyncio
async def test_me_enforces_active_account_and_membership_status(
    client: httpx.AsyncClient,
    test_fixtures: dict[str, Any],
) -> None:
    """Inactive account_status or revoked NGO membership_status must return 403."""
    secret = test_fixtures["jwt_secret"]
    suspended_token = jwt.encode(
        {"sub": str(test_fixtures["suspended_id"])},
        secret,
        algorithm="HS256",
    )
    resp_suspended = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {suspended_token}"},
    )
    assert resp_suspended.status_code == 403
    assert resp_suspended.json()["error"]["code"] == "ACCOUNT_INACTIVE"

    revoked_token = jwt.encode(
        {"sub": str(test_fixtures["revoked_ngo_user_id"])},
        secret,
        algorithm="HS256",
    )
    resp_revoked = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {revoked_token}"},
    )
    assert resp_revoked.status_code == 403
    assert resp_revoked.json()["error"]["code"] == "MEMBERSHIP_INACTIVE"
