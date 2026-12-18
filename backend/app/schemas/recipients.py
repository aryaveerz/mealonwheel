"""Pydantic schemas for Phase 2: Uploads, Locations, Recipients (NGO/Fridge), and Admin."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    OperationalStatus,
    RecipientType,
    TempMonitoringCapability,
    UnitCode,
    VerificationStatus,
)


class SignedUploadRequest(BaseModel):
    bucket: str = Field(..., pattern="^(ngo-verification|distribution-evidence)$")
    filename: str = Field(..., min_length=1, max_length=180)
    content_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., ge=1)


class SignedUploadResponse(BaseModel):
    file_id: uuid.UUID
    upload_url: str
    storage_path: str
    expires_in: int


class SignedDownloadResponse(BaseModel):
    download_url: str
    expires_in: int


class LocationCreateRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    address_line_1: str = Field(..., min_length=3, max_length=255)
    locality: str = Field(..., min_length=1, max_length=120)
    city: str = Field(..., min_length=1, max_length=80)
    state: str = Field(..., min_length=1, max_length=80)
    postal_code: str = Field(..., min_length=3, max_length=20)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_primary: bool = False


class LocationDTO(BaseModel):
    id: uuid.UUID
    label: str
    address_line_1: str
    locality: str
    city: str
    state: str
    postal_code: str
    latitude: float | None
    longitude: float | None
    is_primary: bool


class DiscoveredPlaceDTO(BaseModel):
    name: str
    address: str
    latitude: float | None
    longitude: float | None
    types: list[str]
    source: str


class NgoApplicationRequest(BaseModel):
    legal_name: str = Field(..., min_length=2, max_length=200)
    display_name: str = Field(..., min_length=2, max_length=200)
    legal_form: str | None = Field(default=None, max_length=80)
    recipient_type: RecipientType = RecipientType.NGO_SHELTER
    operator_name: str | None = Field(default=None, max_length=160)
    accessibility_notes: str | None = Field(default=None, max_length=1000)
    temp_monitoring_capability: TempMonitoringCapability = TempMonitoringCapability.MANUAL_PROBE
    operating_hours: dict[str, Any] | None = None
    maintenance_responsibility: str | None = Field(default=None, max_length=200)
    registration_authority: str | None = Field(default=None, max_length=120)
    registration_number: str | None = Field(default=None, max_length=120)
    operating_area: dict[str, Any] | None = None
    food_categories_accepted: list[str] = Field(default_factory=list)
    collection_capability: str = Field(default="NGO_OWN_VEHICLE", max_length=64)
    storage_capability: dict[str, Any] = Field(
        default_factory=lambda: {
            "cold_storage": False,
            "hot_holding": False,
            "frozen_storage": False,
        }
    )
    max_service_radius_km: float = Field(default=15.0, ge=1.0, le=100.0)
    submit_for_review: bool = True

    @model_validator(mode="after")
    def validate_community_fridge_fields(self) -> NgoApplicationRequest:
        """Ensure Community Fridge submissions include non-blank operator and maintenance info."""
        if self.recipient_type == RecipientType.COMMUNITY_FRIDGE and self.submit_for_review:
            missing: list[str] = []
            if not (self.operator_name and self.operator_name.strip()):
                missing.append("operator_name")
            if not self.operating_hours:
                missing.append("operating_hours")
            if not (self.maintenance_responsibility and self.maintenance_responsibility.strip()):
                missing.append("maintenance_responsibility")
            if missing:
                raise ValueError(
                    f"Community Fridge requires {', '.join(missing)} before submission"
                )
        return self


class NgoDocumentRegisterRequest(BaseModel):
    document_type: str = Field(..., min_length=2, max_length=64)
    storage_path: str = Field(..., min_length=3, max_length=512)
    mime_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., ge=1)


class NgoProfileDTO(BaseModel):
    id: uuid.UUID
    legal_name: str
    display_name: str
    recipient_type: RecipientType
    operator_name: str | None
    accessibility_notes: str | None
    temp_monitoring_capability: TempMonitoringCapability
    operating_hours: dict[str, Any] | None
    maintenance_responsibility: str | None
    verification_status: VerificationStatus
    operational_status: OperationalStatus
    food_categories_accepted: list[str]
    collection_capability: str
    storage_capability: dict[str, Any]
    current_demand: int
    available_intake_capacity: int
    last_availability_updated_at: datetime
    registration_authority: str | None = None
    registration_number: str | None = None
    max_service_radius_km: float | None = None
    capacity_window_id: uuid.UUID | None = None
    capacity_unit_code: UnitCode | None = None
    capacity_total: int | None = None
    capacity_remaining: int | None = None
    capacity_minimum_quantity: int | None = None
    capacity_window_start: datetime | None = None
    capacity_window_end: datetime | None = None


class LiveCapacityUpdateRequest(BaseModel):
    unit_code: UnitCode = UnitCode.SERVINGS
    current_demand: int = Field(..., ge=0)
    available_intake_capacity: int = Field(..., ge=0)
    minimum_quantity: int = Field(default=1, ge=1)
    partial_acceptance_allowed: bool = True
    food_categories_accepted: list[str] | None = None
    collection_availability: dict[str, Any] | None = None
    collection_capability: str | None = Field(default=None, max_length=64)
    storage_capability: dict[str, Any] | None = None
    window_start: datetime
    window_end: datetime


class NgoCapacityResponse(BaseModel):
    ngo_id: uuid.UUID
    unit_code: UnitCode
    current_demand: int
    total_capacity: int
    remaining_capacity: int
    minimum_quantity: int
    partial_acceptance_allowed: bool
    window_start: datetime
    window_end: datetime
    last_availability_updated_at: datetime


class AdminVerificationDecisionRequest(BaseModel):
    decision: VerificationStatus
    reason_code: str = Field(..., min_length=2, max_length=80)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_decision(self) -> AdminVerificationDecisionRequest:
        allowed = {
            VerificationStatus.UNDER_REVIEW,
            VerificationStatus.MORE_INFORMATION_REQUIRED,
            VerificationStatus.VERIFIED,
            VerificationStatus.REJECTED,
            VerificationStatus.SUSPENDED,
            VerificationStatus.REVALIDATION_REQUIRED,
        }
        if self.decision not in allowed:
            raise ValueError(f"Unsupported Admin verification decision: {self.decision}")
        return self
