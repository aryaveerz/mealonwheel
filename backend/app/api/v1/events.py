"""Real-time SSE event stream and user-scoped in-app notifications."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.security import AuthenticatedActor, get_current_actor
from app.models.core import Notification
from app.services.events import event_broker

router = APIRouter(prefix="/api/v1", tags=["events"])


class NotificationDTO(BaseModel):
    id: uuid.UUID
    event_type: str
    title: str
    body: str
    resource_type: str | None
    resource_id: uuid.UUID | None
    is_read: bool
    created_at: datetime


@router.get("/events/stream")
async def stream_events(
    once: bool = Query(default=False),
    _actor: AuthenticatedActor = Depends(get_current_actor),
) -> StreamingResponse:
    """Stream real-time Server-Sent Events (SSE) for offers, custody, and exceptions."""
    return StreamingResponse(
        event_broker.subscribe(once=once),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/notifications", response_model=list[NotificationDTO])
async def list_notifications(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationDTO]:
    """List in-app notifications belonging strictly to the authenticated user."""
    rows = (
        await db.scalars(
            select(Notification)
            .where(Notification.user_id == actor.user_id)
            .order_by(Notification.created_at.desc())
        )
    ).all()
    return [
        NotificationDTO(
            id=n.id,
            event_type=n.event_type,
            title=n.title,
            body=n.body,
            resource_type=n.resource_type,
            resource_id=n.resource_id,
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationDTO)
async def mark_notification_read(
    notification_id: uuid.UUID,
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> NotificationDTO:
    """Mark a user-owned notification as read."""
    notif = await db.scalar(select(Notification).where(Notification.id == notification_id))
    if notif is None:
        raise AppError(
            code="NOTIFICATION_NOT_FOUND",
            message="Notification not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if notif.user_id != actor.user_id:
        raise AppError(
            code="FORBIDDEN",
            message="Cannot modify another user's notification.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    notif.is_read = True
    await db.commit()
    await db.refresh(notif)
    return NotificationDTO(
        id=notif.id,
        event_type=notif.event_type,
        title=notif.title,
        body=notif.body,
        resource_type=notif.resource_type,
        resource_id=notif.resource_id,
        is_read=notif.is_read,
        created_at=notif.created_at,
    )
