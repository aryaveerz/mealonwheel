"""Unit tests for the Supabase provisioning and verification script."""

from __future__ import annotations

import httpx
import pytest
from app.core.config import Settings
from app.scripts.setup_supabase import (
    ensure_private_bucket,
    find_rls_lockdown_path,
    validate_supabase_settings,
    verify_auth_config,
)


def test_find_rls_lockdown_path_exists() -> None:
    """The infra/supabase_rls_lockdown.sql file must resolve from the repo root."""
    path = find_rls_lockdown_path()
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "REVOKE ALL ON SCHEMA public FROM anon, authenticated" in content


def test_validate_supabase_settings_detects_placeholders() -> None:
    """Placeholder values from .env.example must be flagged before connecting."""
    settings = Settings(
        database_url="postgresql+psycopg://postgres:postgres@localhost:5432/mealonwheel",
        supabase_url="https://your-project.supabase.co",
        supabase_service_role_key="backend-only-secret",
        supabase_jwt_secret_or_jwks_url="configure-according-to-auth-setup",
    )
    errors = validate_supabase_settings(settings)
    assert len(errors) == 4


def test_validate_supabase_settings_accepts_real_values() -> None:
    """Non-placeholder Supabase settings pass validation."""
    settings = Settings(
        database_url="postgresql+psycopg://postgres:pw@db.abcd.supabase.co:5432/postgres",
        supabase_url="https://abcd.supabase.co",
        supabase_service_role_key="sb_secret_live_key_value",
        supabase_jwt_secret_or_jwks_url="https://abcd.supabase.co/auth/v1/.well-known/jwks.json",
    )
    assert validate_supabase_settings(settings) == []


@pytest.mark.asyncio
async def test_ensure_private_bucket_creates_missing_bucket() -> None:
    """Missing buckets (404) are created with public=False."""
    requests_seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append((request.method, str(request.url)))
        if request.method == "GET":
            return httpx.Response(404, json={"error": "not_found"})
        if request.method == "POST":
            return httpx.Response(200, json={"name": "ngo-verification"})
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        status_str = await ensure_private_bucket(
            client,
            "https://abcd.supabase.co",
            "sb_secret_live",
            "ngo-verification",
        )
    assert status_str == "created"
    assert requests_seen[0][0] == "GET"
    assert requests_seen[1][0] == "POST"


@pytest.mark.asyncio
async def test_ensure_private_bucket_rejects_public_bucket() -> None:
    """Existing buckets marked public=True must fail validation."""
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, json={"id": "ngo-verification", "public": True})
    )
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(RuntimeError, match="public; private bucket required"):
            await ensure_private_bucket(
                client,
                "https://abcd.supabase.co",
                "sb_secret_live",
                "ngo-verification",
            )


@pytest.mark.asyncio
async def test_verify_auth_config_jwks_and_hs256() -> None:
    """JWKS URL checks for keys array; HS256 checks minimum secret length."""
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, json={"keys": [{"kid": "k1"}]})
    )
    async with httpx.AsyncClient(transport=transport) as client:
        assert (
            await verify_auth_config(
                client, "https://abcd.supabase.co/auth/v1/.well-known/jwks.json"
            )
            == "jwks_ok"
        )
        assert await verify_auth_config(client, "a" * 40) == "hs256_secret_configured"
        with pytest.raises(RuntimeError, match="too short"):
            await verify_auth_config(client, "short")
