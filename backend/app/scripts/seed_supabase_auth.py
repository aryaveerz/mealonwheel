"""Seed Supabase Auth users that match existing MealOnWheel profile rows.

Only the Auth identities are created. Roles and status still come from the
FastAPI profiles table, which stays the sole data-access boundary.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings, get_settings

DEFAULT_SEED_PASSWORD = "MealOnWheel@2026"  # noqa: S105


@dataclass(frozen=True, slots=True)
class SeedProfile:
    """Minimal profile record needed to create a matching Supabase Auth identity."""

    id: str
    email: str
    display_name: str
    primary_role: str


def _admin_headers(service_role_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
        "Content-Type": "application/json",
    }


async def list_auth_users(
    client: httpx.AsyncClient,
    supabase_url: str,
    service_role_key: str,
) -> list[dict[str, Any]]:
    """Return all existing Supabase Auth users (paginated admin listing)."""
    base = supabase_url.rstrip("/")
    users: list[dict[str, Any]] = []
    page = 1
    while True:
        resp = await client.get(
            f"{base}/auth/v1/admin/users",
            headers=_admin_headers(service_role_key),
            params={"page": page, "per_page": 1000},
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Failed to list Supabase Auth users: {resp.status_code}")
        payload = resp.json()
        batch = payload.get("users", payload if isinstance(payload, list) else [])
        if not batch:
            break
        users.extend(batch)
        if len(batch) < 1000:
            break
        page += 1
    return users


async def ensure_auth_user(
    client: httpx.AsyncClient,
    supabase_url: str,
    service_role_key: str,
    profile: SeedProfile,
    password: str,
    existing_ids: set[str],
) -> str:
    """Create one Auth user if missing; return 'created' or 'exists'."""
    if profile.id in existing_ids:
        return "exists"
    base = supabase_url.rstrip("/")
    resp = await client.post(
        f"{base}/auth/v1/admin/users",
        headers=_admin_headers(service_role_key),
        json={
            "id": profile.id,
            "email": profile.email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"display_name": profile.display_name},
            "app_metadata": {"primary_role": profile.primary_role},
        },
    )
    if resp.status_code >= 400:
        detail = resp.text[:300]
        raise RuntimeError(
            f"Failed to create Supabase Auth user {profile.email}: {resp.status_code} {detail}"
        )
    existing_ids.add(profile.id)
    return "created"


async def load_seed_profiles(database_url: str) -> list[SeedProfile]:
    """Read email-backed profile rows from the application database."""
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT id::text, email, display_name, primary_role::text "
                        "FROM profiles WHERE email IS NOT NULL ORDER BY id"
                    )
                )
            ).all()
        return [
            SeedProfile(
                id=str(row[0]),
                email=str(row[1]),
                display_name=str(row[2]),
                primary_role=str(row[3]),
            )
            for row in rows
        ]
    finally:
        await engine.dispose()


async def run_seed(
    settings: Settings,
    *,
    password: str,
    profiles: Sequence[SeedProfile] | None = None,
) -> dict[str, int]:
    """Ensure every profile row has a matching confirmed Supabase Auth user."""
    if not settings.supabase_url.strip() or not settings.supabase_service_role_key.strip():
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
    profile_rows = (
        list(profiles) if profiles is not None else await load_seed_profiles(settings.database_url)
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        existing = await list_auth_users(
            client, settings.supabase_url, settings.supabase_service_role_key
        )
        existing_ids = {str(user.get("id")) for user in existing}
        created = 0
        skipped = 0
        for profile in profile_rows:
            outcome = await ensure_auth_user(
                client,
                settings.supabase_url,
                settings.supabase_service_role_key,
                profile,
                password,
                existing_ids,
            )
            if outcome == "created":
                created += 1
            else:
                skipped += 1
    return {"profiles": len(profile_rows), "created": created, "skipped": skipped}


def main() -> None:
    """CLI entrypoint to seed Supabase Auth identities for existing profiles."""
    parser = argparse.ArgumentParser(
        description="Seed Supabase Auth users for MealOnWheel profiles."
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("SEED_AUTH_PASSWORD", DEFAULT_SEED_PASSWORD),
        help="Password for newly created development accounts.",
    )
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        result = asyncio.run(run_seed(get_settings(), password=args.password))
    except Exception as exc:
        print(f"Supabase Auth seed failed: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Supabase Auth seed complete: {result}")


if __name__ == "__main__":
    main()
