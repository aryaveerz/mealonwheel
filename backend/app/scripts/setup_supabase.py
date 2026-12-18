"""Supabase provisioning and connection verification script for MealOnWheel.

Validates configured Supabase environment settings, applies PostgREST
lockdown SQL (`infra/supabase_rls_lockdown.sql`), ensures private storage
buckets exist, and verifies Auth JWKS/JWT configuration.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings, get_settings

PLACEHOLDER_MARKERS = (
    "your-project.supabase.co",
    "backend-only-secret",
    "configure-according-to-auth-setup",
)


def find_rls_lockdown_path() -> Path:
    """Locate infra/supabase_rls_lockdown.sql relative to the repository root."""
    repo_root = Path(__file__).resolve().parents[3]
    candidate = repo_root / "infra" / "supabase_rls_lockdown.sql"
    if not candidate.exists():
        raise FileNotFoundError(f"RLS lockdown SQL not found at {candidate}")
    return candidate


def validate_supabase_settings(settings: Settings) -> list[str]:
    """Return a list of configuration errors if Supabase values are missing or placeholders."""
    errors: list[str] = []
    if not settings.supabase_url.strip() or any(
        m in settings.supabase_url for m in PLACEHOLDER_MARKERS
    ):
        errors.append("SUPABASE_URL is missing or still set to a placeholder.")
    if not settings.supabase_service_role_key.strip() or any(
        m in settings.supabase_service_role_key for m in PLACEHOLDER_MARKERS
    ):
        errors.append("SUPABASE_SERVICE_ROLE_KEY is missing or still set to a placeholder.")
    if not settings.supabase_jwt_secret_or_jwks_url.strip() or any(
        m in settings.supabase_jwt_secret_or_jwks_url for m in PLACEHOLDER_MARKERS
    ):
        errors.append(
            "SUPABASE_JWT_SECRET_OR_JWKS_URL is missing or still set to a placeholder."
        )
    if "localhost" in settings.database_url or "127.0.0.1" in settings.database_url:
        errors.append(
            "DATABASE_URL still points to localhost; set it to your Supabase Postgres URI."
        )
    return errors


async def apply_rls_lockdown(engine: AsyncEngine, sql_path: Path) -> None:
    """Execute the PostgREST RLS lockdown SQL script against the target PostgreSQL database."""
    raw_sql = await asyncio.to_thread(sql_path.read_text, encoding="utf-8")
    # Strip transaction wrapper lines because SQLAlchemy async connection manages its own txn.
    statements = [
        line
        for line in raw_sql.splitlines()
        if line.strip().upper() not in {"BEGIN;", "COMMIT;"}
    ]
    cleaned_sql = "\n".join(statements)
    async with engine.begin() as conn:
        raw_conn = await conn.get_raw_connection()
        driver_conn: Any = raw_conn.driver_connection
        await driver_conn.execute(cleaned_sql)


async def ensure_private_bucket(
    client: httpx.AsyncClient,
    supabase_url: str,
    service_role_key: str,
    bucket_name: str,
    *,
    verify_only: bool = False,
) -> str:
    """Ensure a private Supabase Storage bucket exists; return 'exists' or 'created'."""
    base = supabase_url.rstrip("/")
    headers = {
        "Authorization": f"Bearer {service_role_key}",
        "apikey": service_role_key,
    }
    get_resp = await client.get(f"{base}/storage/v1/bucket/{bucket_name}", headers=headers)
    if get_resp.status_code == 200:
        data: dict[str, Any] = get_resp.json()
        if data.get("public") is True:
            raise RuntimeError(
                f"Bucket '{bucket_name}' is public; private bucket required."
            )
        return "exists"
    is_missing = get_resp.status_code == 404 or (
        get_resp.status_code == 400
        and ("NoSuchBucket" in get_resp.text or "Bucket not found" in get_resp.text)
    )
    if not is_missing:
        raise RuntimeError(
            f"Unexpected status {get_resp.status_code} checking bucket '{bucket_name}'."
        )
    if verify_only:
        raise RuntimeError(f"Private bucket '{bucket_name}' does not exist.")

    create_resp = await client.post(
        f"{base}/storage/v1/bucket",
        headers=headers,
        json={"id": bucket_name, "name": bucket_name, "public": False},
    )
    if create_resp.status_code >= 400:
        raise RuntimeError(
            f"Failed to create bucket '{bucket_name}': {create_resp.status_code}"
        )
    return "created"


async def verify_auth_config(
    client: httpx.AsyncClient,
    jwt_secret_or_jwks_url: str,
) -> str:
    """Verify JWKS endpoint reachability when a URL is configured, or validate HS256 secret."""
    value = jwt_secret_or_jwks_url.strip()
    if value.startswith("http://") or value.startswith("https://"):
        resp = await client.get(value)
        if resp.status_code != 200 or "keys" not in resp.json():
            raise RuntimeError(f"JWKS endpoint check failed at {value}: {resp.status_code}")
        return "jwks_ok"
    if len(value) < 32:
        raise RuntimeError("SUPABASE_JWT_SECRET_OR_JWKS_URL HMAC secret is too short.")
    return "hs256_secret_configured"


async def run_setup(settings: Settings, *, verify_only: bool = False) -> dict[str, Any]:
    """Run Supabase DB connectivity, RLS lockdown, private bucket setup, and Auth check."""
    errors = validate_supabase_settings(settings)
    if errors:
        raise RuntimeError("Invalid Supabase configuration:\n- " + "\n- ".join(errors))

    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

        if not verify_only:
            await apply_rls_lockdown(engine, find_rls_lockdown_path())

        async with httpx.AsyncClient(timeout=10.0) as client:
            ngo_bucket = await ensure_private_bucket(
                client,
                settings.supabase_url,
                settings.supabase_service_role_key,
                settings.storage_bucket_ngo_docs,
                verify_only=verify_only,
            )
            ev_bucket = await ensure_private_bucket(
                client,
                settings.supabase_url,
                settings.supabase_service_role_key,
                settings.storage_bucket_evidence,
                verify_only=verify_only,
            )
            auth_status = await verify_auth_config(
                client,
                settings.supabase_jwt_secret_or_jwks_url,
            )

        return {
            "database": "ok",
            "rls_lockdown": "skipped_verify_only" if verify_only else "applied",
            "buckets": {
                settings.storage_bucket_ngo_docs: ngo_bucket,
                settings.storage_bucket_evidence: ev_bucket,
            },
            "auth": auth_status,
        }
    finally:
        await engine.dispose()


def main() -> None:
    """CLI entrypoint for Supabase provisioning and verification."""
    parser = argparse.ArgumentParser(description="Setup and verify MealOnWheel Supabase.")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Validate connection, buckets, and auth without applying RLS SQL or creating buckets.",
    )
    args = parser.parse_args()

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    settings = get_settings()
    try:
        result = asyncio.run(run_setup(settings, verify_only=args.verify_only))
    except Exception as exc:
        print(f"Supabase setup failed: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Supabase setup succeeded: {result}")


if __name__ == "__main__":
    main()
