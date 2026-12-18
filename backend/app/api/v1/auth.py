"""Authenticated session bootstrap endpoint (/api/v1/me)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import rate_limit_key, rate_limiter
from app.core.security import AuthenticatedActor, decode_bearer_claims, get_current_actor
from app.models.core import AuditLog, DonorProfile, Ngo, Profile
from app.models.enums import AccountStatus, DonorType, PrimaryRole
from app.schemas.auth import (
    DonorContextDTO,
    MeResponse,
    NgoContextDTO,
    OtpRequestBody,
    OtpRequestResponse,
    OtpVerifyBody,
    OtpVerifyResponse,
    ProfileBootstrapRequest,
)
from app.services.otp_auth import request_email_otp, verify_email_otp

router = APIRouter(prefix="/api/v1", tags=["auth"])


@router.post(
    "/auth/otp/request",
    response_model=OtpRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_otp(
    payload: OtpRequestBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OtpRequestResponse:
    """Send a branded six-digit MealOnWheel verification code to the email address."""
    rate_limiter.check(f"otp-request:{rate_limit_key(request)}", 10)
    return await request_email_otp(db, payload.email, settings)


@router.post("/auth/otp/verify", response_model=OtpVerifyResponse)
async def verify_otp(
    payload: OtpVerifyBody,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OtpVerifyResponse:
    """Verify the email OTP and return a Supabase Auth session for the account."""
    rate_limiter.check(f"otp-verify:{rate_limit_key(request)}", 20)
    return await verify_email_otp(db, payload.email, payload.code, settings)


@router.post("/auth/bootstrap", response_model=MeResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap_profile(
    payload: ProfileBootstrapRequest,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeResponse:
    """Create the first profile row for a Supabase-authenticated user after signup."""
    claims = decode_bearer_claims(authorization, settings)
    raw_sub = claims.get("sub")
    if not raw_sub:
        raise AppError(
            code="INVALID_TOKEN",
            message="Token missing subject claim.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    try:
        user_id = uuid.UUID(str(raw_sub))
    except ValueError as exc:
        raise AppError(
            code="INVALID_TOKEN",
            message="Token subject is not a valid UUID.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    existing = await db.scalar(select(Profile).where(Profile.id == user_id))
    if existing is not None:
        raise AppError(
            code="PROFILE_ALREADY_EXISTS",
            message="Profile already exists for this account.",
            status_code=status.HTTP_409_CONFLICT,
        )
    raw_email = claims.get("email")
    email = (
        str(raw_email).strip().lower()
        if isinstance(raw_email, str) and raw_email.strip()
        else None
    )
    if email is not None:
        email_owner = await db.scalar(select(Profile).where(Profile.email == email))
        if email_owner is not None:
            raise AppError(
                code="EMAIL_IN_USE",
                message="An account profile already uses this email.",
                status_code=status.HTTP_409_CONFLICT,
            )

    role = PrimaryRole(payload.role)
    profile = Profile(
        id=user_id,
        display_name=payload.display_name.strip(),
        primary_role=role,
        account_status=AccountStatus.ACTIVE,
        email=email,
        phone=payload.phone.strip() if payload.phone else None,
    )
    db.add(profile)
    await db.flush()
    donor_profile: DonorProfile | None = None
    if role == PrimaryRole.DONOR:
        donor_profile = DonorProfile(user_id=user_id, donor_type=DonorType.INDIVIDUAL)
        db.add(donor_profile)
    db.add(
        AuditLog(
            actor_id=user_id,
            actor_role=role.value,
            action="PROFILE_BOOTSTRAPPED",
            resource_type="PROFILE",
            resource_id=user_id,
            details={"primary_role": role.value},
        )
    )
    await db.commit()
    return MeResponse(
        user_id=profile.id,
        display_name=profile.display_name,
        email=profile.email,
        primary_role=profile.primary_role,
        account_status=profile.account_status,
        is_demo=False,
        donor_profile=(
            DonorContextDTO(
                id=donor_profile.id,
                donor_type=donor_profile.donor_type,
                business_name=donor_profile.business_name,
                business_type=donor_profile.business_type,
            )
            if donor_profile is not None
            else None
        ),
        ngo=None,
        capabilities={
            "can_create_donation": role == PrimaryRole.DONOR,
            "can_manage_capacity": role == PrimaryRole.NGO_MEMBER,
            "can_admin_verify": False,
        },
    )


@router.get("/me", response_model=MeResponse)
async def get_me(
    actor: AuthenticatedActor = Depends(get_current_actor),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Return the active user's profile, role, and donor or recipient context."""
    donor_ctx: DonorContextDTO | None = None
    ngo_ctx: NgoContextDTO | None = None
    capabilities: dict[str, bool] = {
        "can_create_donation": actor.primary_role == PrimaryRole.DONOR,
        "can_manage_capacity": actor.primary_role == PrimaryRole.NGO_MEMBER,
        "can_admin_verify": actor.primary_role == PrimaryRole.ADMIN,
    }

    if actor.primary_role == PrimaryRole.DONOR:
        donor = await db.scalar(
            select(DonorProfile).where(DonorProfile.user_id == actor.user_id)
        )
        if donor is not None:
            donor_ctx = DonorContextDTO(
                id=donor.id,
                donor_type=donor.donor_type,
                business_name=donor.business_name,
                business_type=donor.business_type,
            )
    elif actor.primary_role == PrimaryRole.NGO_MEMBER and actor.ngo_id is not None:
        ngo = await db.scalar(select(Ngo).where(Ngo.id == actor.ngo_id))
        if ngo is not None and actor.ngo_membership_status is not None:
            ngo_ctx = NgoContextDTO(
                id=ngo.id,
                display_name=ngo.display_name,
                recipient_type=ngo.recipient_type,
                verification_status=ngo.verification_status,
                operational_status=ngo.operational_status,
                membership_status=actor.ngo_membership_status,
            )

    return MeResponse(
        user_id=actor.user_id,
        display_name=actor.display_name,
        email=actor.email,
        primary_role=actor.primary_role,
        account_status=actor.account_status,
        is_demo=actor.is_demo,
        donor_profile=donor_ctx,
        ngo=ngo_ctx,
        capabilities=capabilities,
    )
