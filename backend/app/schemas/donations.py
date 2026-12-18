"""Pydantic schemas for Phase 3: Donations, Matching, Allocations, and Cold-Chain Custody."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    AllocationStatus,
    ContaminationStatus,
    CustodyStage,
    DonationStatus,
    EligibilityStatus,
    EvidenceReviewStatus,
    ReadingSource,
    RecipientType,
    TempMonitoringCapability,
    ThermalRegime,
    UnitCode,
)


class DonationItemCreateRequest(BaseModel):
    """Payload for a single food item within a surplus donation submission."""

    name: str = Field(..., min_length=1, max_length=160)
    food_category: str = Field(..., min_length=1, max_length=64)
    dietary_type: str = Field(default="VEG", min_length=1, max_length=32)
    allergen_tags: list[str] = Field(default_factory=list)
    is_pre_packed: bool = False
    fssai_license_no: str | None = Field(default=None, max_length=32)
    batch_lot_no: str | None = Field(default=None, max_length=64)
    unit_code: UnitCode
    quantity_offered: int = Field(..., gt=0)
    thermal_regime: ThermalRegime
    temp_at_submission_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    contamination_status: ContaminationStatus = ContaminationStatus.NO_KNOWN_CONTAMINATION
    prepared_at: datetime
    last_suitable_consumption_time: datetime

    @model_validator(mode="after")
    def validate_item_constraints(self) -> DonationItemCreateRequest:
        """Enforce time ordering and mandatory pre-packed FSSAI metadata."""
        if self.last_suitable_consumption_time <= self.prepared_at:
            raise ValueError("last_suitable_consumption_time must be after prepared_at")
        if self.is_pre_packed:
            missing: list[str] = []
            if not (self.fssai_license_no and self.fssai_license_no.strip()):
                missing.append("fssai_license_no")
            if not (self.batch_lot_no and self.batch_lot_no.strip()):
                missing.append("batch_lot_no")
            if missing:
                raise ValueError(
                    f"Pre-packed items require {', '.join(missing)}"
                )
        return self


class DonationCreateRequest(BaseModel):
    """Payload for creating a surplus food donation with one or more items."""

    location_id: uuid.UUID
    pickup_responsibility: str = Field(default="NGO_OWN", min_length=1, max_length=32)
    donor_safety_confirmed: bool
    good_samaritan_ack: bool
    pickup_ready_from: datetime
    pickup_deadline_at: datetime
    notes: str | None = Field(default=None, max_length=2000)
    items: list[DonationItemCreateRequest] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_donor_confirmations(self) -> DonationCreateRequest:
        """Require donor safety confirmation, Good Samaritan ack, and valid pickup window."""
        if not self.donor_safety_confirmed:
            raise ValueError("donor_safety_confirmed must be True")
        if not self.good_samaritan_ack:
            raise ValueError("good_samaritan_ack must be True")
        if self.pickup_deadline_at <= self.pickup_ready_from:
            raise ValueError("pickup_deadline_at must be after pickup_ready_from")
        return self


class DonationItemDTO(BaseModel):
    """Serialized representation of a donation line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    donation_id: uuid.UUID
    name: str
    food_category: str
    dietary_type: str
    allergen_tags: list[str]
    is_pre_packed: bool
    fssai_license_no: str | None
    batch_lot_no: str | None
    unit_code: UnitCode
    quantity_offered: int
    remaining_quantity: int
    thermal_regime: ThermalRegime
    temp_at_submission_c: float | None
    contamination_status: ContaminationStatus
    eligibility_status: EligibilityStatus
    prepared_at: datetime
    last_suitable_consumption_time: datetime


class PickupLocationDTO(BaseModel):
    """Pickup address block embedded in a donation response."""

    id: uuid.UUID
    label: str = ""
    address_line_1: str = ""
    locality: str = ""
    city: str = ""
    state: str | None = None
    postal_code: str = ""
    latitude: float | None = None
    longitude: float | None = None


class DonationCancelRequest(BaseModel):
    """Donor or Admin request to cancel a donation before pickup starts."""

    reason_code: str = Field(default="DONOR_CANCELLED", min_length=2, max_length=64)
    note: str | None = Field(default=None, max_length=500)


class DonationDTO(BaseModel):
    """Serialized representation of a surplus donation and its items."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference_code: str
    donor_user_id: uuid.UUID
    location_id: uuid.UUID
    status: DonationStatus
    pickup_responsibility: str
    donor_safety_confirmed: bool
    good_samaritan_ack: bool
    pickup_ready_from: datetime
    pickup_deadline_at: datetime
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[DonationItemDTO] = Field(default_factory=list)
    pickup_location: PickupLocationDTO | None = None
    donor_display_name: str | None = None
    allocation_groups: list[AllocationGroupDTO] = Field(default_factory=list)


class MatchingRequest(BaseModel):
    """Optional parameters for deterministic matching candidate discovery."""

    donation_item_id: uuid.UUID | None = None
    max_results: int = Field(default=10, ge=1, le=50)
    include_ineligible: bool = False
    freshness_sla_minutes: int = Field(default=120, ge=5, le=1440)


class MatchingCandidateDTO(BaseModel):
    """Deterministic matching candidate with time-feasibility breakdown and score."""

    ngo_id: uuid.UUID
    capacity_window_id: uuid.UUID | None = None
    display_name: str
    recipient_type: RecipientType
    eligible: bool
    exclusion_reasons: list[str] = Field(default_factory=list)
    explanation_codes: list[str] = Field(default_factory=list)
    score: float = 0.0
    distance_km: float
    approx_distance_km: float = 0.0
    eta_source: str
    t_dispatch_min: int
    t_pickup_min: int
    t_travel_min: int
    t_handover_min: int
    t_total_min: int
    safety_buffer_min: int
    time_feasible: bool
    remaining_safe_window_min: float | None = None
    unit_code: UnitCode | None = None
    current_demand: int = 0
    available_intake_capacity: int
    minimum_quantity: int
    partial_acceptance_allowed: bool = True
    last_availability_updated_at: datetime
    latitude: float | None = None
    longitude: float | None = None
    locality: str | None = None
    city: str | None = None
    storage_capability: dict[str, Any] = Field(default_factory=dict)
    food_categories_accepted: list[str] = Field(default_factory=list)
    operator_name: str | None = None
    operating_hours: dict[str, Any] | None = None
    temp_monitoring_capability: TempMonitoringCapability | None = None
    accessibility_notes: str | None = None
    maintenance_responsibility: str | None = None


class SuggestedSplitDTO(BaseModel):
    """Suggested item allocation slice produced by the bounded subset split solver."""

    donation_item_id: uuid.UUID
    ngo_id: uuid.UUID
    capacity_window_id: uuid.UUID
    display_name: str
    unit_code: UnitCode
    suggested_quantity: int
    score: float


class MatchingResponse(BaseModel):
    """Matching result containing ranked candidates and per-item suggested splits."""

    donation_id: uuid.UUID
    candidates: list[MatchingCandidateDTO] = Field(default_factory=list)
    suggested_splits: dict[uuid.UUID, list[SuggestedSplitDTO]] = Field(default_factory=dict)


class AllocationSplitItemRequest(BaseModel):
    """Single NGO-item allocation slice requested by the donor."""

    donation_item_id: uuid.UUID
    ngo_id: uuid.UUID
    capacity_window_id: uuid.UUID | None = None
    unit_code: UnitCode
    allocated_quantity: int = Field(..., gt=0)


class AllocationCreateRequest(BaseModel):
    """Transactional multi-recipient allocation creation request."""

    splits: list[AllocationSplitItemRequest] = Field(..., min_length=1)
    donor_confirmed: bool = True
    response_ttl_minutes: int = Field(default=30, ge=5, le=240)


class AllocationAcceptRequest(BaseModel):
    """NGO acceptance payload for an offered allocation."""

    accepted_quantity: int | None = Field(default=None, gt=0)
    pickup_owner_id: uuid.UUID | None = None


class AllocationRejectRequest(BaseModel):
    """NGO rejection payload for an offered allocation."""

    reason_code: str = Field(..., min_length=2, max_length=120)
    note: str | None = Field(default=None, max_length=500)


class CustodyCheckpointCreateRequest(BaseModel):
    """Payload to record a temperature and condition reading at one of the 5 custody stages."""

    stage: CustodyStage
    temperature_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    reading_source: ReadingSource
    packaging_condition: str | None = Field(default=None, max_length=120)
    transport_mode: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)
    recorded_at: datetime | None = None


class CustodyCheckpointDTO(BaseModel):
    """Serialized 5-stage chain-of-custody checkpoint record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    allocation_id: uuid.UUID
    stage: CustodyStage
    temperature_c: float | None
    reading_source: ReadingSource
    packaging_condition: str | None
    transport_mode: str | None
    notes: str | None
    recorded_by: uuid.UUID
    recorded_at: datetime


class AllocationOfferSummaryDTO(BaseModel):
    """Stage-gated allocation summary exposing coarse locality only prior to ACCEPTED."""

    id: uuid.UUID
    group_id: uuid.UUID | None = None
    donation_id: uuid.UUID
    donation_item_id: uuid.UUID
    ngo_id: uuid.UUID
    capacity_window_id: uuid.UUID
    status: AllocationStatus
    unit_code: UnitCode
    allocated_quantity: int
    amended_quantity: int | None = None
    item_name: str | None = None
    thermal_regime: ThermalRegime | None = None
    coarse_locality: str | None = None
    coarse_city: str | None = None
    approx_distance_km: float | None = None
    t_dispatch_min: int
    t_pickup_min: int
    t_travel_min: int
    t_handover_min: int
    t_total_min: int
    safety_buffer_min: int
    time_feasible: bool
    response_deadline_at: datetime
    created_at: datetime


class AllocationConfirmedDetailDTO(AllocationOfferSummaryDTO):
    """Stage-gated detail DTO exposing exact address/contact after ACCEPTED + pickup_owner_id."""

    pickup_owner_id: uuid.UUID | None = None
    accepted_at: datetime | None = None
    donor_confirmed_at: datetime | None = None
    collected_at: datetime | None = None
    received_at: datetime | None = None
    received_quantity: int | None = None
    exact_address: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    donor_contact_name: str | None = None
    donor_contact_phone: str | None = None
    custody_checkpoints: list[CustodyCheckpointDTO] = Field(default_factory=list)


class AmendmentRequest(BaseModel):
    """NGO request to amend an offered allocation to a smaller quantity."""

    amended_quantity: int = Field(..., gt=0)
    reason: str | None = Field(default=None, max_length=300)


class AmendmentConfirmRequest(BaseModel):
    """Donor confirmation or rejection of an NGO quantity amendment."""

    approve: bool
    note: str | None = Field(default=None, max_length=300)


class HandoverVerifyRequest(BaseModel):
    """Handover verification payload using 6-digit PIN and pickup temperature probe reading."""

    handover_pin: str = Field(..., min_length=4, max_length=12)
    temperature_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    reading_source: ReadingSource = ReadingSource.MANUAL_PROBE
    packaging_condition: str | None = Field(default=None, max_length=120)
    received_quantity: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=1000)


class DistributionReportCreateRequest(BaseModel):
    """Final distribution or community fridge stock-in report payload."""

    distributed_quantity: int = Field(..., ge=0)
    unaccounted_quantity: int = Field(default=0, ge=0)
    disposition_code: str = Field(
        default="DISTRIBUTED_TO_BENEFICIARIES", min_length=2, max_length=64
    )
    distribution_location: str = Field(..., min_length=2, max_length=200)
    distributed_at: datetime
    notes: str | None = Field(default=None, max_length=2000)
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list)


class DistributionReportDTO(BaseModel):
    """Serialized distribution report record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    allocation_id: uuid.UUID
    ngo_id: uuid.UUID
    distributed_quantity: int
    unaccounted_quantity: int
    disposition_code: str
    distribution_location: str
    distributed_at: datetime
    review_status: EvidenceReviewStatus
    notes: str | None
    submitted_by: uuid.UUID
    created_at: datetime


class AllocationGroupItemDTO(BaseModel):
    """One item row inside a grouped NGO offer."""

    allocation_id: uuid.UUID
    donation_item_id: uuid.UUID
    item_name: str | None = None
    food_category: str | None = None
    dietary_type: str | None = None
    allergen_tags: list[str] = Field(default_factory=list)
    thermal_regime: ThermalRegime | None = None
    unit_code: UnitCode
    allocated_quantity: int
    amended_quantity: int | None = None
    received_quantity: int | None = None
    status: AllocationStatus
    custody_checkpoints: list[CustodyCheckpointDTO] = Field(default_factory=list)
    distribution_report: DistributionReportDTO | None = None


class AllocationGroupDTO(BaseModel):
    """NGO-scoped offer with shared PIN, collector token, timing, and stage-gated details."""

    id: uuid.UUID
    donation_id: uuid.UUID
    donation_reference: str | None = None
    ngo_id: uuid.UUID
    ngo_name: str | None = None
    ngo_recipient_type: RecipientType | None = None
    status: AllocationStatus
    handover_pin: str | None = None
    collector_token: str | None = None
    coarse_locality: str | None = None
    coarse_city: str | None = None
    approx_distance_km: float | None = None
    t_dispatch_min: int = 0
    t_pickup_min: int = 0
    t_travel_min: int = 0
    t_handover_min: int = 0
    t_total_min: int = 0
    safety_buffer_min: int = 0
    time_feasible: bool = True
    response_deadline_at: datetime | None = None
    accepted_at: datetime | None = None
    pickup_owner_id: uuid.UUID | None = None
    exact_address: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    donor_contact_name: str | None = None
    donor_contact_phone: str | None = None
    created_at: datetime | None = None
    items: list[AllocationGroupItemDTO] = Field(default_factory=list)
    distribution_reports: list[DistributionReportDTO] = Field(default_factory=list)


class CollectorHandoverRequest(BaseModel):
    """Public collector handover verification using the group PIN."""

    handover_pin: str = Field(..., min_length=4, max_length=12)
    temperature_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    reading_source: ReadingSource = ReadingSource.UNAVAILABLE
    packaging_condition: str | None = Field(default=None, max_length=120)
    received_quantities: dict[uuid.UUID, int] = Field(default_factory=dict)
    notes: str | None = Field(default=None, max_length=1000)


class CollectorGroupItemDTO(BaseModel):
    """Item view exposed on the public collector link."""

    allocation_id: uuid.UUID
    item_name: str
    food_category: str
    dietary_type: str
    thermal_regime: ThermalRegime
    unit_code: UnitCode
    allocated_quantity: int
    status: AllocationStatus


class CollectorGroupDTO(BaseModel):
    """Minimal token-scoped pickup view. No NGO documents or other offers are exposed."""

    group_id: uuid.UUID
    donation_id: uuid.UUID
    donation_reference: str
    ngo_name: str
    status: AllocationStatus
    pickup_address: str | None = None
    locality: str | None = None
    city: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    donor_display_name: str | None = None
    donor_contact_phone: str | None = None
    pickup_ready_from: datetime | None = None
    pickup_deadline_at: datetime | None = None
    items: list[CollectorGroupItemDTO] = Field(default_factory=list)


class GroupAmendmentItemRequest(BaseModel):
    """Per-item amended quantity for a grouped offer amendment."""

    allocation_id: uuid.UUID
    amended_quantity: int = Field(..., gt=0)


class GroupAmendmentRequest(BaseModel):
    """NGO request to reduce one or more items in a grouped offer."""

    amended_quantity: int | None = Field(default=None, gt=0)
    items: list[GroupAmendmentItemRequest] = Field(default_factory=list)
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def require_any_quantity(self) -> GroupAmendmentRequest:
        if self.amended_quantity is None and not self.items:
            raise ValueError("Provide amended_quantity or items")
        return self


class GroupHandoverVerifyRequest(BaseModel):
    """Collector or NGO handover verification for all items in a group."""

    handover_pin: str = Field(..., min_length=4, max_length=12)
    temperature_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    reading_source: ReadingSource = ReadingSource.MANUAL_PROBE
    packaging_condition: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    received_quantities: dict[uuid.UUID, int] = Field(default_factory=dict)


class GroupReceiptRequest(BaseModel):
    """NGO receipt confirmation for all items in a group (HANDOVER custody stage)."""

    temperature_c: float | None = Field(default=None, ge=-50.0, le=150.0)
    reading_source: ReadingSource = ReadingSource.UNAVAILABLE
    packaging_condition: str | None = Field(default=None, max_length=120)
    transport_mode: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)
    received_quantities: dict[uuid.UUID, int] = Field(default_factory=dict)


class GroupDistributionItemRequest(BaseModel):
    """Per-item distribution or disposal quantities."""

    allocation_id: uuid.UUID
    distributed_quantity: int = Field(..., ge=0)
    unaccounted_quantity: int = Field(default=0, ge=0)
    disposition_code: str | None = Field(default=None, max_length=64)


class GroupDistributionReportRequest(BaseModel):
    """Group-level final report with per-item quantities and optional fridge fields."""

    items: list[GroupDistributionItemRequest] = Field(default_factory=list)
    distribution_location: str = Field(..., min_length=2, max_length=200)
    distributed_at: datetime
    description: str | None = Field(default=None, max_length=2000)
    disposition_code: str = Field(
        default="DISTRIBUTED_TO_BENEFICIARIES", min_length=2, max_length=64
    )
    fridge_stock_in_temp_c: float | None = Field(default=None, ge=-50.0, le=80.0)
    fridge_cleared_qty: int | None = Field(default=None, ge=0)
    fridge_disposed_qty: int | None = Field(default=None, ge=0)
    evidence_file_ids: list[uuid.UUID] = Field(default_factory=list)


DonationDTO.model_rebuild()
