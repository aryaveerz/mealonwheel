"""Idempotency-Key verification and response replay backed by idempotency_keys."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.core import IdempotencyKey


def hash_payload(payload: Any) -> str:
    """Compute a canonical SHA-256 hex digest for a JSON-serializable payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def check_idempotency(
    db: AsyncSession,
    actor_id: uuid.UUID,
    route_key: str,
    idempotency_key: str | None,
    payload: Any,
) -> tuple[int, dict[str, Any]] | None:
    """Return cached (status_code, body) on exact replay, or raise 409 on payload mismatch."""
    if not idempotency_key:
        return None
    req_hash = hash_payload(payload)
    existing = await db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.actor_id == actor_id,
            IdempotencyKey.route_key == route_key,
            IdempotencyKey.idempotency_key == idempotency_key,
        )
    )
    if existing is None:
        return None
    if existing.request_hash != req_hash:
        raise AppError(
            code="IDEMPOTENCY_CONFLICT",
            message="Idempotency-Key was reused with a different request payload.",
            status_code=status.HTTP_409_CONFLICT,
        )
    return existing.response_status, existing.response_body


async def store_idempotency(
    db: AsyncSession,
    actor_id: uuid.UUID,
    route_key: str,
    idempotency_key: str | None,
    payload: Any,
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    """Persist an idempotency record within the active database transaction."""
    if not idempotency_key:
        return
    record = IdempotencyKey(
        actor_id=actor_id,
        route_key=route_key,
        idempotency_key=idempotency_key,
        request_hash=hash_payload(payload),
        response_status=response_status,
        response_body=response_body,
    )
    db.add(record)
