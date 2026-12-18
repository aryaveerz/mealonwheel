"""Unit tests for the Brevo and console email adapters."""

from __future__ import annotations

import httpx
import pytest
from app.core.config import Settings
from app.integrations.email import send_offer_notification_emails, send_transactional_email


@pytest.mark.asyncio
async def test_console_email_logs_without_network() -> None:
    settings = Settings(
        app_env="test",
        email_provider="console",
        email_api_key="",
        email_from_address="",
    )
    ok = await send_transactional_email(
        settings,
        to_email="recipient@example.test",
        to_name="Recipient",
        subject="Hello",
        html_content="<p>Hello</p>",
    )
    assert ok is True


@pytest.mark.asyncio
async def test_brevo_email_sends_expected_payload() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(201, json={"messageId": "<test@brevo>"})

    settings = Settings(
        app_env="test",
        email_provider="brevo",
        email_api_key="xkeysib-test-key",
        email_from_address="no-reply@example.test",
        email_from_name="MealOnWheel",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok = await send_transactional_email(
            settings,
            to_email="recipient@example.test",
            to_name="Recipient",
            subject="Offer ready",
            html_content="<p>Offer ready</p>",
            text_content="Offer ready",
            client=client,
        )
    assert ok is True
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.brevo.com/v3/smtp/email"
    assert request.headers["api-key"] == "xkeysib-test-key"
    body = request.read().decode("utf-8")
    assert '"email":"no-reply@example.test"' in body
    assert '"email":"recipient@example.test"' in body
    assert "Offer ready" in body


@pytest.mark.asyncio
async def test_brevo_missing_config_returns_false() -> None:
    settings = Settings(
        app_env="test",
        email_provider="brevo",
        email_api_key="",
        email_from_address="",
    )
    ok = await send_transactional_email(
        settings,
        to_email="recipient@example.test",
        to_name="Recipient",
        subject="Hello",
        html_content="<p>Hello</p>",
    )
    assert ok is False


@pytest.mark.asyncio
async def test_brevo_provider_error_returns_false() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Key not found"})

    settings = Settings(
        app_env="test",
        email_provider="brevo",
        email_api_key="xkeysib-bad",
        email_from_address="no-reply@example.test",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok = await send_transactional_email(
            settings,
            to_email="recipient@example.test",
            to_name="Recipient",
            subject="Hello",
            html_content="<p>Hello</p>",
            client=client,
        )
    assert ok is False


@pytest.mark.asyncio
async def test_offer_notifications_skip_empty_recipient_list() -> None:
    settings = Settings(app_env="test", email_provider="console")
    delivered = await send_offer_notification_emails(
        settings,
        recipients=[],
        donation_reference="RF-DEMO-0001",
    )
    assert delivered == 0
