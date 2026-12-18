"""In-memory sliding-window rate limiter returning 429 Too Many Requests with Retry-After."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request, status

from app.core.exceptions import AppError


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        """Record a request for key or raise AppError(429) if limit is exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])) + 1)
                raise AppError(
                    code="RATE_LIMITED",
                    message="Rate limit exceeded. Please retry later.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        """Clear all recorded buckets (primarily for test isolation)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def rate_limit_key(request: Request, actor_id: str | None = None) -> str:
    """Build a deterministic rate-limit key from actor ID or client IP."""
    if actor_id:
        return f"actor:{actor_id}"
    client_host = request.client.host if request.client else "unknown"
    return f"ip:{client_host}"
