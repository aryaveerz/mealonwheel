"""In-process asyncio event broker for Server-Sent Events (SSE) live updates."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any


class EventBroker:
    """Broadcasts JSON operational events to connected SSE subscribers."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        """Push an event to all active SSE queues without blocking."""
        event = {
            "event": event_type,
            "data": payload,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        for q in list(self._subscribers):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await q.put(event)

    async def subscribe(self, once: bool = False) -> AsyncIterator[str]:
        """Yield SSE-formatted frames for connected clients."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(q)
        try:
            init_payload = json.dumps(
                {"status": "connected", "timestamp": datetime.now(UTC).isoformat()}
            )
            yield f"event: connected\ndata: {init_payload}\n\n"
            if once:
                return
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {item['event']}\ndata: {json.dumps(item['data'])}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self._subscribers.discard(q)


event_broker = EventBroker()
