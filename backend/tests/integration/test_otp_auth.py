"""Integration tests for passwordless email OTP delivery and Supabase session exchange."""

from __future__ import annotations

import asyncio
import json
import re
import sys
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.models.core import AuthOtpChallenge, Profile
from app.services.otp_auth import request_email_otp, verify_email_otp
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a real PostgreSQL session and remove OTP test rows afterwards."""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    email = "otp-e2e@example.test"
    async with factory() as session:
        await session.execute(delete(AuthOtpChallenge).where(AuthOtpChallenge.email == email))
        await session.commit()
        yield session
        await session.execute(delete(AuthOtpChallenge).where(AuthOtpChallenge.email == email))
        await session.commit()
    await engine.dispose()


def test_settings() -> Settings:
    return Settings(
        app_env="test",
        email_provider="brevo",
        email_api_key="xkeysib-test",
        email_from_address="sender@example.test",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="service-test-key",
        handover_pin_hmac_secret="otp-test-hmac-secret-with-enough-length-123456",
        auth_otp_resend_seconds=15,
    )


def _mock_transport(
    captured: dict[str, object],
    *,
    auth_user_id: str,
    existing_user: bool = False,
) -> httpx.MockTransport:
    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        path = request.url.path
        if "api.brevo.com" in url:
            body = json.loads(request.read().decode("utf-8"))
            captured["email_body"] = body
            return httpx.Response(201, json={"messageId": "<otp@brevo>"})
        if path.endswith("/auth/v1/admin/users") and request.method == "GET":
            payload = {"users": [{"id": auth_user_id, "email": "otp-e2e@example.test"}]}
            return httpx.Response(200, json=payload if existing_user else {"users": []})
        if path.endswith("/auth/v1/admin/users") and request.method == "POST":
            return httpx.Response(201, json={"id": auth_user_id, "email": "otp-e2e@example.test"})
        if path.endswith("/auth/v1/admin/generate_link"):
            return httpx.Response(
                200,
                json={"id": auth_user_id, "hashed_token": "hashed-token-value"},
            )
        if path.endswith("/auth/v1/verify"):
            location = (
                "http://localhost:5173/auth/callback"
                "#access_token=access-token-value&refresh_token=refresh-token-value"
                "&expires_in=3600&expires_at=1893456000&token_type=bearer"
            )
            return httpx.Response(303, headers={"Location": location})
        raise AssertionError(f"Unexpected HTTP request: {request.method} {url}")

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_otp_request_and_verify_full_flow(db_session: AsyncSession) -> None:
    """A branded OTP email is sent, wrong codes fail, and the right code returns a session."""
    captured: dict[str, object] = {}
    auth_id = str(uuid.uuid4())
    settings = test_settings()
    transport = _mock_transport(captured, auth_user_id=auth_id)
    async with httpx.AsyncClient(transport=transport) as client:
        sent = await request_email_otp(
            db_session, "OTP-E2E@Example.Test", settings, client=client
        )
        assert sent.status == "sent"
        body = captured["email_body"]
        assert isinstance(body, dict)
        html_content = str(body["htmlContent"])
        assert "MealOnWheel" in html_content
        match = re.search(r'<div style="[^"]*">(\d{6})</div>', html_content)
        assert match is not None
        code = match.group(1)
        assert "MealOnWheel verification code" in str(body["subject"])
        assert code not in str(body["subject"])

        # Stored challenge never persists the plaintext code.
        row = await db_session.scalar(
            select(AuthOtpChallenge).where(AuthOtpChallenge.email == "otp-e2e@example.test")
        )
        assert row is not None
        assert code not in row.code_hash

        # Cooldown rejects an immediate second request.
        with pytest.raises(AppError) as cooldown:
            await request_email_otp(
                db_session, "otp-e2e@example.test", settings, client=client
            )
        assert cooldown.value.code == "OTP_COOLDOWN"

        # Wrong code increments attempts and returns 401.
        wrong = "000000" if code != "000000" else "111111"
        with pytest.raises(AppError) as bad:
            await verify_email_otp(
                db_session, "otp-e2e@example.test", wrong, settings, client=client
            )
        assert bad.value.code == "INVALID_OTP"

        # Correct code returns real Supabase session tokens.
        verified = await verify_email_otp(
            db_session, "otp-e2e@example.test", code, settings, client=client
        )
        assert str(verified.user_id) == auth_id
        assert verified.access_token == "access-token-value"
        assert verified.refresh_token == "refresh-token-value"
        assert verified.profile_exists is False

        # A consumed code cannot be replayed.
        with pytest.raises(AppError) as replay:
            await verify_email_otp(
                db_session, "otp-e2e@example.test", code, settings, client=client
            )
        assert replay.value.code == "INVALID_OTP"


@pytest.mark.asyncio
async def test_otp_existing_profile_flag(db_session: AsyncSession) -> None:
    """Verification reports profile_exists=True when the profile row already exists."""
    seed = await db_session.scalar(select(Profile).limit(1))
    assert seed is not None
    captured: dict[str, object] = {}
    settings = test_settings()
    settings.supabase_url = "https://project.supabase.co"
    transport = _mock_transport(captured, auth_user_id=str(seed.id), existing_user=True)
    async with httpx.AsyncClient(transport=transport) as client:
        await request_email_otp(db_session, "otp-e2e@example.test", settings, client=client)
        body = captured["email_body"]
        assert isinstance(body, dict)
        code = re.search(r'<div style="[^"]*">(\d{6})</div>', str(body["htmlContent"]))
        assert code is not None
        verified = await verify_email_otp(
            db_session, "otp-e2e@example.test", code.group(1), settings, client=client
        )
        assert verified.profile_exists is True


@pytest.mark.asyncio
async def test_otp_rejects_invalid_email_and_expired_code(db_session: AsyncSession) -> None:
    """Invalid emails fail validation and expired challenges cannot be verified."""
    settings = test_settings()
    with pytest.raises(AppError) as invalid:
        await request_email_otp(db_session, "not-an-email", settings)
    assert invalid.value.code == "INVALID_EMAIL"

    now = datetime.now(UTC)
    challenge = AuthOtpChallenge(
        email="expired-otp@example.test",
        code_hash="unused",
        expires_at=now - timedelta(minutes=1),
        created_at=now - timedelta(minutes=10),
        attempts=0,
    )
    db_session.add(challenge)
    await db_session.commit()
    try:
        with pytest.raises(AppError) as expired:
            await verify_email_otp(
                db_session, "expired-otp@example.test", "123456", settings
            )
        assert expired.value.code == "OTP_EXPIRED"
    finally:
        await db_session.execute(
            delete(AuthOtpChallenge).where(AuthOtpChallenge.email == "expired-otp@example.test")
        )
        await db_session.commit()
