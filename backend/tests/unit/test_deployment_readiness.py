"""Production deployment readiness checks for Dockerfile, Compose, RLS, and Env contracts."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_dockerfile_production_hardening() -> None:
    """Backend Dockerfile runs as non-root user and binds PORT cleanly."""
    dockerfile = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "USER appuser" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert "${PORT:-8000}" in dockerfile


def test_docker_compose_postgres16_healthcheck() -> None:
    """docker-compose.yml defines Postgres 16 with pg_isready healthcheck and backend."""
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "postgres:16-alpine" in compose
    assert "pg_isready" in compose
    assert "condition: service_healthy" in compose


def test_supabase_rls_lockdown_covers_all_tables() -> None:
    """supabase_rls_lockdown.sql revokes anon/authenticated and enables RLS on all 20 tables."""
    sql = (ROOT / "infra" / "supabase_rls_lockdown.sql").read_text(encoding="utf-8")
    assert "REVOKE ALL ON SCHEMA public FROM anon, authenticated" in sql
    expected_tables = (
        "profiles",
        "donor_profiles",
        "locations",
        "ngos",
        "ngo_memberships",
        "ngo_documents",
        "ngo_capacity_windows",
        "donations",
        "donation_items",
        "allocations",
        "allocation_groups",
        "auth_otp_challenges",
        "custody_checkpoints",
        "distribution_reports",
        "evidence_attachments",
        "notifications",
        "audit_logs",
        "idempotency_keys",
        "operational_exceptions",
        "ai_runs",
    )
    for tbl in expected_tables:
        assert f"'{tbl}'" in sql
        assert "ENABLE ROW LEVEL SECURITY" in sql


def test_env_example_contains_backend_and_frontend_contracts() -> None:
    """.env.example documents all required backend, AI, Geo, Storage, and VITE_* keys."""
    env_text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in (
        "APP_ENV=",
        "DEMO_MODE=",
        "DATABASE_URL=",
        "SUPABASE_SERVICE_ROLE_KEY=",
        "LLM_API_KEY=",
        "LLM_TIMEOUT_SECONDS=",
        "GOOGLE_MAPS_API_KEY=",
        "VITE_API_BASE_URL=",
        "VITE_SUPABASE_URL=",
        "VITE_SUPABASE_ANON_KEY=",
        "VITE_DEMO_MODE=",
    ):
        assert key in env_text
