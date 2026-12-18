"""Unit tests for the Supabase Auth seeding script."""

from __future__ import annotations

import httpx
import pytest
from app.scripts.seed_supabase_auth import SeedProfile, ensure_auth_user


@pytest.mark.asyncio
async def test_ensure_auth_user_creates_missing_identity() -> None:
    """A missing profile identity is created with email confirmation enabled."""
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "method": request.method,
                "url": str(request.url),
                "body": request.content.decode("utf-8"),
            }
        )
        return httpx.Response(200, json={"id": "u1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await ensure_auth_user(
            client,
            "https://abcd.supabase.co",
            "sb_secret_live",
            SeedProfile(
                id="11111111-1111-1111-1111-111111111101",
                email="donor@example.test",
                display_name="Demo Donor",
                primary_role="DONOR",
            ),
            "Password@123",
            set(),
        )
    assert result == "created"
    assert seen[0]["method"] == "POST"
    assert str(seen[0]["url"]).endswith("/auth/v1/admin/users")
    assert '"email_confirm":true' in str(seen[0]["body"]).replace(" ", "").lower()


@pytest.mark.asyncio
async def test_ensure_auth_user_skips_existing_identity() -> None:
    """Existing Auth identities are not rewritten or duplicated."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json={"id": "u1"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await ensure_auth_user(
            client,
            "https://abcd.supabase.co",
            "sb_secret_live",
            SeedProfile(
                id="11111111-1111-1111-1111-111111111101",
                email="donor@example.test",
                display_name="Demo Donor",
                primary_role="DONOR",
            ),
            "Password@123",
            {"11111111-1111-1111-1111-111111111101"},
        )
    assert result == "exists"
    assert calls == []
