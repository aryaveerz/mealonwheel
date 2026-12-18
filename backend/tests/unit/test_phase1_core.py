"""Unit tests for Phase 1 core invariants: Settings, RateLimiter, JWT, Idempotency."""

from __future__ import annotations

import time
import uuid

import jwt
import pytest
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.idempotency import hash_payload
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import _decode_supabase_jwt


def test_production_blocks_demo_mode() -> None:
    """APP_ENV=production must fail fast if DEMO_MODE=true."""
    with pytest.raises(RuntimeError, match="DEMO_MODE=true"):
        Settings(
            app_env="production",
            demo_mode=True,
            storage_signing_secret="prod-secret-value-123456",
            handover_pin_hmac_secret="prod-hmac-value-123456",
            cors_allowed_origins="https://mealonwheel.vercel.app",
        )


def test_production_blocks_dev_secrets_and_wildcard_cors() -> None:
    """APP_ENV=production must reject dev-only secrets and wildcard CORS."""
    with pytest.raises(RuntimeError, match="dev-only"):
        Settings(
            app_env="production",
            demo_mode=False,
            storage_signing_secret="dev-only-signing-secret-change-in-prod",
            handover_pin_hmac_secret="dev-only-hmac-secret-change-in-prod",
            cors_allowed_origins="https://mealonwheel.vercel.app",
        )

    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        Settings(
            app_env="production",
            demo_mode=False,
            storage_signing_secret="prod-secret-value-123456",
            handover_pin_hmac_secret="prod-hmac-value-123456",
            cors_allowed_origins="*",
        )


def test_rate_limiter_enforces_limit_with_retry_after() -> None:
    """SlidingWindowRateLimiter raises 429 with Retry-After once limit is exceeded."""
    limiter = SlidingWindowRateLimiter()
    limiter.check("actor:test-1", limit=2, window_seconds=60)
    limiter.check("actor:test-1", limit=2, window_seconds=60)
    with pytest.raises(AppError) as exc_info:
        limiter.check("actor:test-1", limit=2, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "RATE_LIMITED"
    assert int(exc_info.value.headers["Retry-After"]) >= 1


def test_jwt_hs256_decode_valid_and_expired() -> None:
    """JWT decoder accepts valid HS256 tokens and rejects expired tokens."""
    secret = "unit-test-hs256-secret-key-32-bytes-minimum"
    settings = Settings(
        app_env="test",
        supabase_jwt_secret_or_jwks_url=secret,
    )
    user_id = str(uuid.uuid4())
    valid_token = jwt.encode(
        {"sub": user_id, "exp": int(time.time()) + 300},
        secret,
        algorithm="HS256",
    )
    claims = _decode_supabase_jwt(valid_token, settings)
    assert claims["sub"] == user_id

    expired_token = jwt.encode(
        {"sub": user_id, "exp": int(time.time()) - 10},
        secret,
        algorithm="HS256",
    )
    with pytest.raises(AppError) as exc_info:
        _decode_supabase_jwt(expired_token, settings)
    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "INVALID_TOKEN"


def test_idempotency_payload_hash_is_canonical() -> None:
    """Canonical payload hashing ignores key ordering."""
    assert hash_payload({"a": 1, "b": 2}) == hash_payload({"b": 2, "a": 1})
    assert hash_payload({"a": 1, "b": 2}) != hash_payload({"a": 1, "b": 3})
