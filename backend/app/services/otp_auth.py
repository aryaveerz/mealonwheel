# ruff: noqa: E501 - inline transactional email HTML uses long style attributes.
"""Passwordless email OTP sign-in and signup backed by Brevo and Supabase Auth.

The backend generates and verifies the six-digit code, delivers a branded
MealOnWheel email through Brevo, then exchanges the verified identity for a
real Supabase Auth session using the service-role admin link flow. Existing
Supabase password accounts are never modified.
"""

from __future__ import annotations

import hmac
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.integrations.email import send_transactional_email
from app.models.core import AuthOtpChallenge, Profile
from app.schemas.auth import OtpRequestResponse, OtpVerifyResponse
from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger("app.auth.otp")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def normalize_email(raw_email: str) -> str:
    """Return a lower-case email or raise a 422 validation error."""
    email = raw_email.strip().lower()
    if len(email) > 254 or not _EMAIL_PATTERN.match(email):
        raise AppError(
            code="INVALID_EMAIL",
            message="Enter a valid email address.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return email


def _hash_code(settings: Settings, email: str, code: str) -> str:
    message = f"mealonwheel-otp:{email}:{code}".encode()
    return hmac.new(
        settings.handover_pin_hmac_secret.encode("utf-8"), message, sha256
    ).hexdigest()


def _otp_email_html(code: str, expires_minutes: int) -> str:
    return f"""\
<div style="margin:0;padding:0;background:#f4f1ea;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f1ea;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:20px;overflow:hidden;border:1px solid #e7e2d8;">
          <tr>
            <td style="background:#1f513f;padding:26px 32px;">
              <div style="font-size:22px;font-weight:700;letter-spacing:-0.02em;color:#ffffff;">MealOnWheel</div>
              <div style="margin-top:4px;font-size:13px;color:#d6eadf;">Rescue surplus food. Share it with care.</div>
            </td>
          </tr>
          <tr>
            <td style="padding:34px 32px 10px 32px;">
              <h1 style="margin:0 0 10px 0;font-size:24px;line-height:1.25;color:#1c2a24;">Verify your email to create your MealOnWheel account</h1>
              <p style="margin:0;font-size:15px;line-height:1.65;color:#52615a;">Enter this one-time code on the verification page to continue. The code is valid for {expires_minutes} minutes and works only once.</p>
            </td>
          </tr>
          <tr>
            <td align="center" style="padding:22px 32px;">
              <div style="display:inline-block;background:#f4f8f5;border:1px solid #cfe3d6;border-radius:16px;padding:20px 28px;">
                <div style="font-size:12px;font-weight:700;letter-spacing:0.14em;text-transform:uppercase;color:#4b6b5b;">Your verification code</div>
                <div style="margin-top:8px;font-size:38px;font-weight:800;letter-spacing:0.32em;color:#1f513f;font-family:'Courier New',Courier,monospace;">{code}</div>
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:6px 32px 28px 32px;">
              <div style="background:#fbf7ee;border:1px solid #eee2c8;border-radius:12px;padding:14px 16px;font-size:13px;line-height:1.6;color:#73613c;">
                For your safety, never share this code. MealOnWheel will never ask for your code by phone, chat, or email reply.
              </div>
              <p style="margin:20px 0 0 0;font-size:13px;line-height:1.6;color:#7a8881;">If you did not request this code, you can ignore this email. No account is created until the code is verified.</p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 32px;background:#f8f6f1;border-top:1px solid #ece8df;font-size:12px;line-height:1.6;color:#7a8881;">
              MealOnWheel &middot; Surplus food recovery and cold-chain coordination
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</div>"""


def _otp_email_text(code: str, expires_minutes: int) -> str:
    return (
        f"MealOnWheel verification code: {code}\n"
        f"Enter this code on the verification page to create or sign in to your "
        f"MealOnWheel account. The code expires in {expires_minutes} minutes.\n"
        "If you did not request this code, ignore this email."
    )


def _admin_headers(settings: Settings) -> dict[str, str]:
    key = settings.supabase_service_role_key.strip()
    return {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": "application/json",
    }


def _supabase_base(settings: Settings) -> str:
    return settings.supabase_url.rstrip("/")


def _redirect_url(settings: Settings) -> str:
    if settings.auth_otp_redirect_url.strip():
        return settings.auth_otp_redirect_url.strip()
    origins = settings.cors_origins_list
    origin = origins[0] if origins else "http://localhost:5173"
    return f"{origin.rstrip('/')}/auth/callback"


async def _find_or_create_supabase_user(
    client: httpx.AsyncClient,
    settings: Settings,
    email: str,
) -> str:
    base = _supabase_base(settings)
    headers = _admin_headers(settings)
    page = 1
    while True:
        resp = await client.get(
            f"{base}/auth/v1/admin/users",
            headers=headers,
            params={"page": page, "per_page": 1000},
        )
        if resp.status_code >= 400:
            raise AppError(
                code="AUTH_PROVIDER_ERROR",
                message="Authentication provider is unavailable. Try again.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        payload = resp.json()
        users = payload.get("users", payload if isinstance(payload, list) else [])
        for user in users:
            if str(user.get("email", "")).strip().lower() == email:
                return str(user["id"])
        if len(users) < 1000:
            break
        page += 1

    create = await client.post(
        f"{base}/auth/v1/admin/users",
        headers=headers,
        json={
            "email": email,
            "email_confirm": True,
            "password": secrets.token_urlsafe(32),
            "user_metadata": {"display_name": email.split("@", 1)[0][:60]},
        },
    )
    if create.status_code in (200, 201):
        return str(create.json()["id"])
    if create.status_code in (400, 409, 422):
        # Concurrent OTP requests may have created the identity first.
        listed = await client.get(
            f"{base}/auth/v1/admin/users",
            headers=headers,
            params={"page": 1, "per_page": 1000},
        )
        if listed.status_code == 200:
            for user in listed.json().get("users", []):
                if str(user.get("email", "")).strip().lower() == email:
                    return str(user["id"])
    raise AppError(
        code="AUTH_PROVIDER_ERROR",
        message="Could not prepare your account. Try again.",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def _parse_session_fragment(location: str) -> dict[str, str]:
    fragment = urlparse(location).fragment
    parsed = parse_qs(fragment)
    return {key: values[0] for key, values in parsed.items() if values}


async def _create_supabase_session(
    client: httpx.AsyncClient,
    settings: Settings,
    email: str,
) -> tuple[uuid.UUID, dict[str, Any]]:
    base = _supabase_base(settings)
    headers = _admin_headers(settings)
    raw_user_id = await _find_or_create_supabase_user(client, settings, email)
    try:
        user_id = uuid.UUID(raw_user_id)
    except ValueError as exc:
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Authentication provider returned an invalid user.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc

    link = await client.post(
        f"{base}/auth/v1/admin/generate_link",
        headers=headers,
        json={"type": "magiclink", "email": email},
    )
    if link.status_code >= 400:
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Could not create a sign-in session. Try again.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    link_payload = link.json()
    hashed_token = link_payload.get("hashed_token")
    if not hashed_token:
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Could not create a sign-in session. Try again.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    verify = await client.get(
        f"{base}/auth/v1/verify",
        headers={"apikey": settings.supabase_service_role_key.strip()},
        params={
            "token": str(hashed_token),
            "type": "magiclink",
            "redirect_to": _redirect_url(settings),
        },
        follow_redirects=False,
    )
    location = verify.headers.get("location", "")
    if verify.status_code not in (301, 302, 303, 307, 308) or not location:
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Could not create a sign-in session. Try again.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    session = _parse_session_fragment(location)
    if not session.get("access_token") or not session.get("refresh_token"):
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Authentication session was incomplete. Try again.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    return user_id, {
        "access_token": session["access_token"],
        "refresh_token": session["refresh_token"],
        "token_type": session.get("token_type", "bearer"),
        "expires_in": int(session["expires_in"]) if session.get("expires_in") else None,
        "expires_at": int(session["expires_at"]) if session.get("expires_at") else None,
    }


async def request_email_otp(
    db: AsyncSession,
    raw_email: str,
    settings: Settings,
    *,
    client: httpx.AsyncClient | None = None,
) -> OtpRequestResponse:
    """Create a hashed six-digit OTP and deliver the branded HTML email via Brevo."""
    email = normalize_email(raw_email)
    now = datetime.now(UTC)
    latest = await db.scalar(
        select(AuthOtpChallenge)
        .where(AuthOtpChallenge.email == email)
        .order_by(AuthOtpChallenge.created_at.desc())
    )
    if latest is not None:
        elapsed = (now - latest.created_at).total_seconds()
        if elapsed < settings.auth_otp_resend_seconds:
            retry_after = max(1, int(settings.auth_otp_resend_seconds - elapsed) + 1)
            raise AppError(
                code="OTP_COOLDOWN",
                message="Please wait before requesting another code.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
            )

    await db.execute(
        update(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.email == email,
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = AuthOtpChallenge(
        email=email,
        code_hash=_hash_code(settings, email, code),
        expires_at=now + timedelta(seconds=settings.auth_otp_ttl_seconds),
        attempts=0,
        created_at=now,
    )
    db.add(challenge)
    await db.commit()

    expired_minutes = max(1, settings.auth_otp_ttl_seconds // 60)
    delivered = await send_transactional_email(
        settings,
        to_email=email,
        to_name=email.split("@", 1)[0],
        subject="Your MealOnWheel verification code",
        html_content=_otp_email_html(code, expired_minutes),
        text_content=_otp_email_text(code, expired_minutes),
        client=client,
    )
    if not delivered:
        challenge.consumed_at = datetime.now(UTC)
        await db.commit()
        logger.warning("otp_email_delivery_failed", email=email)
        raise AppError(
            code="EMAIL_DELIVERY_FAILED",
            message="We could not send the verification email. Try again shortly.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return OtpRequestResponse(
        status="sent",
        expires_in_seconds=settings.auth_otp_ttl_seconds,
        resend_after_seconds=settings.auth_otp_resend_seconds,
    )


async def verify_email_otp(
    db: AsyncSession,
    raw_email: str,
    code: str,
    settings: Settings,
    *,
    client: httpx.AsyncClient | None = None,
) -> OtpVerifyResponse:
    """Verify an email OTP and return a real Supabase Auth session."""
    email = normalize_email(raw_email)
    now = datetime.now(UTC)
    challenge = await db.scalar(
        select(AuthOtpChallenge)
        .where(
            AuthOtpChallenge.email == email,
            AuthOtpChallenge.consumed_at.is_(None),
        )
        .order_by(AuthOtpChallenge.created_at.desc())
    )
    if challenge is None:
        raise AppError(
            code="INVALID_OTP",
            message="That verification code is not valid. Request a new one.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if challenge.expires_at <= now:
        challenge.consumed_at = now
        await db.commit()
        raise AppError(
            code="OTP_EXPIRED",
            message="That verification code has expired. Request a new one.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if challenge.attempts >= settings.auth_otp_max_attempts:
        raise AppError(
            code="OTP_ATTEMPTS_EXCEEDED",
            message="Too many incorrect attempts. Request a new code.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    expected = _hash_code(settings, email, code.strip())
    if not hmac.compare_digest(expected, challenge.code_hash):
        challenge.attempts += 1
        await db.commit()
        raise AppError(
            code="INVALID_OTP",
            message="That verification code is not correct. Check the code and try again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not settings.supabase_url.strip() or not settings.supabase_service_role_key.strip():
        raise AppError(
            code="AUTH_PROVIDER_ERROR",
            message="Authentication provider is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if client is None:
        async with httpx.AsyncClient(timeout=15.0) as own_client:
            user_id, session = await _create_supabase_session(own_client, settings, email)
    else:
        user_id, session = await _create_supabase_session(client, settings, email)

    profile = await db.scalar(select(Profile.id).where(Profile.id == user_id))
    challenge.consumed_at = datetime.now(UTC)
    await db.commit()
    logger.info("otp_verified", user_id=str(user_id))
    return OtpVerifyResponse(
        user_id=user_id,
        email=email,
        profile_exists=profile is not None,
        **session,
    )
