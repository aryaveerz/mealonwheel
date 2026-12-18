"""Authentication, JWT validation, DEMO_MODE switching, and RBAC dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, Header, Request, status
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limit_key, rate_limiter
from app.models.enums import AccountStatus, MembershipStatus, PrimaryRole

_jwks_clients: dict[str, PyJWKClient] = {}

DEMO_ROLE_DEFAULT_IDS: dict[str, uuid.UUID] = {
    "DONOR": uuid.UUID("11111111-1111-1111-1111-111111111101"),
    "NGO": uuid.UUID("22222222-2222-2222-2222-222222222201"),
    "FRIDGE": uuid.UUID("22222222-2222-2222-2222-222222222205"),
    "ADMIN": uuid.UUID("33333333-3333-3333-3333-333333333301"),
}


@dataclass(slots=True)
class AuthenticatedActor:
    """Resolved and active authenticated user context for a single HTTP request."""

    user_id: uuid.UUID
    primary_role: PrimaryRole
    account_status: AccountStatus
    display_name: str
    email: str | None
    ngo_id: uuid.UUID | None = None
    ngo_membership_status: MembershipStatus | None = None
    is_demo: bool = False


def _decode_supabase_jwt(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a Supabase JWT using either a JWKS URL or shared HMAC secret."""
    secret_or_url = settings.supabase_jwt_secret_or_jwks_url.strip()
    if not secret_or_url:
        raise AppError(
            code="AUTH_NOT_CONFIGURED",
            message="Authentication verifier is not configured.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    try:
        if secret_or_url.startswith("http://") or secret_or_url.startswith("https://"):
            client = _jwks_clients.get(secret_or_url)
            if client is None:
                client = PyJWKClient(secret_or_url)
                _jwks_clients[secret_or_url] = client
            signing_key = client.get_signing_key_from_jwt(token)
            return dict(
                jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256"],
                    options={"verify_aud": False},
                )
            )
        return dict(
            jwt.decode(
                token,
                secret_or_url,
                algorithms=["HS256"],
                options={"verify_aud": False},
            )
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Invalid or expired authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc


def _resolve_demo_user_id(
    x_demo_role: str | None, x_demo_user_id: str | None
) -> uuid.UUID | None:
    if x_demo_user_id:
        try:
            return uuid.UUID(x_demo_user_id.strip())
        except ValueError as exc:
            raise AppError(
                code="INVALID_DEMO_USER",
                message="X-Demo-User-Id must be a valid UUID.",
                status_code=status.HTTP_400_BAD_REQUEST,
            ) from exc
    if x_demo_role:
        role_key = x_demo_role.strip().upper()
        if role_key in DEMO_ROLE_DEFAULT_IDS:
            return DEMO_ROLE_DEFAULT_IDS[role_key]
        raise AppError(
            code="INVALID_DEMO_ROLE",
            message="Unsupported X-Demo-Role value.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return None


def decode_bearer_claims(authorization: str | None, settings: Settings) -> dict[str, Any]:
    """Decode a Supabase bearer JWT from the Authorization header or raise 401."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError(
            code="AUTH_REQUIRED",
            message="Authentication credentials are required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise AppError(
            code="AUTH_REQUIRED",
            message="Authentication credentials are required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return _decode_supabase_jwt(token, settings)


async def _resolve_actor(
    request: Request,
    authorization: str | None,
    x_demo_role: str | None,
    x_demo_user_id: str | None,
    db: AsyncSession,
    settings: Settings,
    *,
    allow_unlinked_ngo: bool = False,
) -> AuthenticatedActor:
    """Resolve the active caller from JWT or demo headers, enforcing status rules."""
    from app.models.core import NgoMembership, Profile

    user_id: uuid.UUID | None = None
    is_demo = False

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        claims = _decode_supabase_jwt(token, settings)
        sub = claims.get("sub")
        if not sub:
            raise AppError(
                code="INVALID_TOKEN",
                message="Token missing subject claim.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        try:
            user_id = uuid.UUID(str(sub))
        except ValueError as exc:
            raise AppError(
                code="INVALID_TOKEN",
                message="Token subject is not a valid UUID.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            ) from exc
    elif (
        (x_demo_role or x_demo_user_id)
        and settings.demo_mode
        and settings.app_env != "production"
    ):
        user_id = _resolve_demo_user_id(x_demo_role, x_demo_user_id)
        is_demo = True

    if user_id is None:
        raise AppError(
            code="AUTH_REQUIRED",
            message="Authentication credentials are required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    rate_limiter.check(rate_limit_key(request, str(user_id)), settings.rate_limit_default_per_min)

    profile = await db.scalar(select(Profile).where(Profile.id == user_id))
    if profile is None:
        raise AppError(
            code="PROFILE_NOT_FOUND",
            message="Authenticated user profile does not exist.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if profile.account_status != AccountStatus.ACTIVE:
        raise AppError(
            code="ACCOUNT_INACTIVE",
            message="User account is not active.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    ngo_id: uuid.UUID | None = None
    membership_status: MembershipStatus | None = None
    if profile.primary_role == PrimaryRole.NGO_MEMBER:
        membership = await db.scalar(
            select(NgoMembership).where(NgoMembership.user_id == profile.id)
        )
        if membership is None or membership.membership_status != MembershipStatus.ACTIVE:
            if not allow_unlinked_ngo:
                raise AppError(
                    code="MEMBERSHIP_INACTIVE",
                    message="NGO membership is missing or inactive.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )
        else:
            ngo_id = membership.ngo_id
            membership_status = membership.membership_status

    return AuthenticatedActor(
        user_id=profile.id,
        primary_role=profile.primary_role,
        account_status=profile.account_status,
        display_name=profile.display_name,
        email=profile.email,
        ngo_id=ngo_id,
        ngo_membership_status=membership_status,
        is_demo=is_demo,
    )


async def get_current_actor(
    request: Request,
    authorization: str | None = Header(default=None),
    x_demo_role: str | None = Header(default=None),
    x_demo_user_id: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedActor:
    """Authenticate caller via Supabase JWT or DEMO_MODE headers and enforce ACTIVE status."""
    return await _resolve_actor(
        request,
        authorization,
        x_demo_role,
        x_demo_user_id,
        db,
        settings,
    )


async def get_onboarding_actor(
    request: Request,
    authorization: str | None = Header(default=None),
    x_demo_role: str | None = Header(default=None),
    x_demo_user_id: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedActor:
    """Allow a fresh NGO user to submit an application before membership exists."""
    return await _resolve_actor(
        request,
        authorization,
        x_demo_role,
        x_demo_user_id,
        db,
        settings,
        allow_unlinked_ngo=True,
    )


def require_roles(*allowed_roles: PrimaryRole) -> Any:
    """FastAPI dependency factory enforcing that the active actor holds one of allowed_roles."""

    async def _guard(
        actor: AuthenticatedActor = Depends(get_current_actor),
    ) -> AuthenticatedActor:
        if actor.primary_role not in allowed_roles:
            raise AppError(
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return actor

    return _guard
