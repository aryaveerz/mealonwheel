"""Pydantic schemas for health and session bootstrap (/api/v1/me)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    AccountStatus,
    DonorType,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    RecipientType,
    VerificationStatus,
)


class HealthResponse(BaseModel):
    status: str
    environment: str
    database: str
    demo_mode: bool


class DonorContextDTO(BaseModel):
    id: uuid.UUID
    donor_type: DonorType
    business_name: str | None
    business_type: str | None


class NgoContextDTO(BaseModel):
    id: uuid.UUID
    display_name: str
    recipient_type: RecipientType
    verification_status: VerificationStatus
    operational_status: OperationalStatus
    membership_status: MembershipStatus


class ProfileBootstrapRequest(BaseModel):
    """First-login profile creation payload for a Supabase-authenticated user."""

    display_name: str = Field(..., min_length=2, max_length=160)
    role: Literal["DONOR", "NGO_MEMBER"]
    phone: str | None = Field(default=None, max_length=32)


class OtpRequestBody(BaseModel):
    """Email address that receives a six-digit MealOnWheel verification code."""

    email: str = Field(..., min_length=3, max_length=254)


class OtpRequestResponse(BaseModel):
    """Generic response for OTP requests; never exposes whether the email exists."""

    status: Literal["sent"] = "sent"
    expires_in_seconds: int
    resend_after_seconds: int


class OtpVerifyBody(BaseModel):
    """Six-digit email OTP submitted by the verification page."""

    email: str = Field(..., min_length=3, max_length=254)
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class OtpVerifyResponse(BaseModel):
    """Supabase Auth session tokens returned after a valid MealOnWheel OTP."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int | None = None
    expires_at: int | None = None
    user_id: uuid.UUID
    email: str
    profile_exists: bool


class MeResponse(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str | None
    primary_role: PrimaryRole
    account_status: AccountStatus
    is_demo: bool
    donor_profile: DonorContextDTO | None = None
    ngo: NgoContextDTO | None = None
    capabilities: dict[str, Any] = {}
