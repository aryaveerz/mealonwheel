"""Strict Pydantic v2 schemas for the 4 zero-tool, non-authoritative AI assistants."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from app.models.enums import ContaminationStatus, ThermalRegime, UnitCode
from pydantic import BaseModel, ConfigDict, Field


class IntakeExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_text: str = Field(..., min_length=3, max_length=4000)
    preferred_unit: UnitCode | None = None


class AiExtractedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    food_name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(default="PREPARED_MEAL", max_length=64)
    dietary_type: str = Field(default="VEG", max_length=32)
    quantity_offered: int | None = Field(default=None, gt=0)
    unit_code: UnitCode | None = None
    thermal_regime: ThermalRegime | None = None
    temp_at_submission_c: float | None = Field(default=None, ge=-40.0, le=120.0)
    contamination_status: ContaminationStatus = ContaminationStatus.UNKNOWN
    served_to_customers: bool | None = None
    evidence_span: str = Field(..., min_length=1, max_length=300)
    confidence_score: float = Field(default=0.8, ge=0.0, le=1.0)


class AiIntakeDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AiExtractedItem] = Field(default_factory=list)
    preparation_time: str | None = None
    last_consumption_time: str | None = None
    pickup_ready_at: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    numeric_cross_check_warnings: list[str] = Field(default_factory=list)
    review_required: bool = True
    safety_certified: Literal[False] = False
    injection_detected: bool = False
    risk_reason: str | None = None
    fallback_used: bool = False
    source_mode: str = "GEMINI_STRUCTURED"


class NgoDocReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ngo_id: uuid.UUID
    document_id: uuid.UUID | None = None
    document_text: str | None = Field(default=None, max_length=15000)


class AiNgoDocExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extracted_org_name: str | None = None
    extracted_registration_number: str | None = None
    document_type_guess: str = "UNKNOWN"
    visible_dates: list[str] = Field(default_factory=list)
    missing_checklist_items: list[str] = Field(default_factory=list)
    mismatch_flags: list[str] = Field(default_factory=list)
    human_review_questions: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=0.7, ge=0.0, le=1.0)
    document_authentic_claimed: Literal[False] = False
    auto_approved: Literal[False] = False
    injection_detected: bool = False
    risk_reason: str | None = None
    fallback_used: bool = False


class NgoDocReviewJobResponse(BaseModel):
    ngo_id: uuid.UUID
    document_id: uuid.UUID
    extraction_status: str
    document_type: str | None = None
    message: str


class MatchExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    donation_id: uuid.UUID
    candidate_summary: dict[str, Any] = Field(default_factory=dict)


class AiMatchExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=1, max_length=600)
    key_factors: list[str] = Field(default_factory=list)
    exclusion_notes: list[str] = Field(default_factory=list)
    authoritative_decision_altered: Literal[False] = False
    fallback_used: bool = False


class OpsSummaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open_exceptions_count: int = Field(default=0, ge=0)
    p0_count: int = Field(default=0, ge=0)
    expired_offers_count: int = Field(default=0, ge=0)
    unassigned_items_count: int = Field(default=0, ge=0)
    notes: list[str] = Field(default_factory=list)


class AiOpsSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str = Field(..., min_length=1, max_length=240)
    priority_actions: list[str] = Field(default_factory=list)
    human_review_required: Literal[True] = True
    fallback_used: bool = False
