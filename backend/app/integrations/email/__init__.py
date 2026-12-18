"""Transactional email delivery through Brevo or the local console adapter."""

from __future__ import annotations

import html
from collections.abc import Sequence

import httpx
from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("app.email")


def _brevo_payload(
    settings: Settings,
    *,
    to_email: str,
    to_name: str,
    subject: str,
    html_content: str,
    text_content: str | None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "sender": {
            "name": settings.email_from_name,
            "email": settings.email_from_address,
        },
        "to": [{"email": to_email, "name": to_name or to_email}],
        "subject": subject,
        "htmlContent": html_content,
    }
    if text_content:
        payload["textContent"] = text_content
    return payload


async def send_transactional_email(
    settings: Settings,
    *,
    to_email: str,
    to_name: str,
    subject: str,
    html_content: str,
    text_content: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Send one transactional email; return False on configuration or provider failure.

    Console mode logs only delivery metadata and never blocks tests. Brevo mode
    sends through the v3 SMTP email API. Failures are logged and returned as
    False so notification delivery never breaks the main business transaction.
    """
    normalized = to_email.strip().lower()
    if not normalized or "@" not in normalized:
        return False

    if settings.email_provider == "console":
        logger.info(
            "email_console_delivery",
            recipient=normalized,
            subject=subject,
            provider="console",
        )
        return True

    if not settings.email_api_key.strip() or not settings.email_from_address.strip():
        logger.warning(
            "email_brevo_not_configured",
            recipient=normalized,
            subject=subject,
            provider="brevo",
        )
        return False

    url = settings.brevo_api_base_url.rstrip("/") + "/smtp/email"
    headers = {
        "api-key": settings.email_api_key.strip(),
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = _brevo_payload(
        settings,
        to_email=normalized,
        to_name=to_name,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
    )
    try:
        if client is None:
            async with httpx.AsyncClient(timeout=8.0) as own_client:
                resp = await own_client.post(url, json=payload, headers=headers)
        else:
            resp = await client.post(url, json=payload, headers=headers)
        if 200 <= resp.status_code < 300:
            logger.info(
                "email_brevo_delivered",
                recipient=normalized,
                subject=subject,
                provider="brevo",
                status_code=resp.status_code,
            )
            return True
        logger.warning(
            "email_brevo_failed",
            recipient=normalized,
            subject=subject,
            provider="brevo",
            status_code=resp.status_code,
        )
        return False
    except Exception as exc:
        logger.warning(
            "email_brevo_error",
            recipient=normalized,
            subject=subject,
            provider="brevo",
            error_type=type(exc).__name__,
        )
        return False


async def send_offer_notification_emails(
    settings: Settings,
    *,
    recipients: Sequence[tuple[str, str]],
    donation_reference: str,
) -> int:
    """Email active NGO members about a new offer; return the delivered count."""
    if not recipients:
        return 0
    safe_reference = html.escape(donation_reference)
    subject = f"New surplus food offer: {donation_reference}"
    html_content = (
        f"<p>A new surplus food offer for donation <strong>{safe_reference}</strong> "
        "is awaiting your response on MealOnWheel.</p>"
        "<p>Sign in to review the offer and respond before the deadline.</p>"
    )
    text_content = (
        f"A new surplus food offer for donation {donation_reference} is awaiting "
        "your response on MealOnWheel. Sign in to review it and respond."
    )
    delivered = 0
    for email, name in recipients:
        ok = await send_transactional_email(
            settings,
            to_email=email,
            to_name=name,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )
        if ok:
            delivered += 1
    return delivered
