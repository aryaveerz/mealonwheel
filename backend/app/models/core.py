"""SQLAlchemy 2.0 ORM models for MealOnWheel (EN2-47)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.enums import (
    AccountStatus,
    AiCapability,
    AllocationStatus,
    ContaminationStatus,
    CustodyStage,
    DonationStatus,
    DonorType,
    EligibilityStatus,
    EvidenceReviewStatus,
    MembershipStatus,
    OperationalStatus,
    PrimaryRole,
    ReadingSource,
    RecipientType,
    TempMonitoringCapability,
    ThermalRegime,
    UnitCode,
    VerificationStatus,
)


def _enum(enum_cls: type[Any], name: str) -> SqlEnum:
    return SqlEnum(enum_cls, name=name, native_enum=False, length=64)


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    primary_role: Mapped[PrimaryRole] = mapped_column(
        _enum(PrimaryRole, "primary_role_enum"), nullable=False
    )
    account_status: Mapped[AccountStatus] = mapped_column(
        _enum(AccountStatus, "account_status_enum"),
        nullable=False,
        default=AccountStatus.ACTIVE,
    )
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    donor_profile: Mapped[DonorProfile | None] = relationship(
        back_populates="user", uselist=False
    )
    ngo_memberships: Mapped[list[NgoMembership]] = relationship(back_populates="user")


class Location(Base):
    __tablename__ = "locations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_type: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    address_line_1: Mapped[str] = mapped_column(String(255), nullable=False)
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(20), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_precision: Mapped[str] = mapped_column(String(32), nullable=False, default="EXACT")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DonorProfile(Base):
    __tablename__ = "donor_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), unique=True
    )
    donor_type: Mapped[DonorType] = mapped_column(
        _enum(DonorType, "donor_type_enum"), nullable=False, default=DonorType.INDIVIDUAL
    )
    business_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    business_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    authorised_contact_role: Mapped[str | None] = mapped_column(String(80), nullable=True)
    default_location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )

    user: Mapped[Profile] = relationship(back_populates="donor_profile")


class Ngo(Base):
    __tablename__ = "ngos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_form: Mapped[str | None] = mapped_column(String(80), nullable=True)
    recipient_type: Mapped[RecipientType] = mapped_column(
        _enum(RecipientType, "recipient_type_enum"),
        nullable=False,
        default=RecipientType.NGO_SHELTER,
    )
    operator_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    accessibility_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    temp_monitoring_capability: Mapped[TempMonitoringCapability] = mapped_column(
        _enum(TempMonitoringCapability, "temp_monitoring_enum"),
        nullable=False,
        default=TempMonitoringCapability.MANUAL_PROBE,
    )
    operating_hours: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    maintenance_responsibility: Mapped[str | None] = mapped_column(String(200), nullable=True)
    registration_authority: Mapped[str | None] = mapped_column(String(120), nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus, "verification_status_enum"),
        nullable=False,
        default=VerificationStatus.APPLICATION_DRAFT,
    )
    operational_status: Mapped[OperationalStatus] = mapped_column(
        _enum(OperationalStatus, "operational_status_enum"),
        nullable=False,
        default=OperationalStatus.ACTIVE,
    )
    operating_area: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    food_categories_accepted: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    collection_availability: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    collection_capability: Mapped[str] = mapped_column(
        String(64), nullable=False, default="NGO_OWN_VEHICLE"
    )
    storage_capability: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {"cold_storage": False, "hot_holding": False, "frozen_storage": False},
    )
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    max_service_radius_km: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    current_demand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_intake_capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_availability_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    memberships: Mapped[list[NgoMembership]] = relationship(back_populates="ngo")
    capacity_windows: Mapped[list[NgoCapacityWindow]] = relationship(back_populates="ngo")

    __table_args__ = (
        CheckConstraint("current_demand >= 0", name="ck_ngos_current_demand_nonneg"),
        CheckConstraint("available_intake_capacity >= 0", name="ck_ngos_avail_cap_nonneg"),
        Index("ix_ngos_status_type", "verification_status", "operational_status", "recipient_type"),
    )


class NgoMembership(Base):
    __tablename__ = "ngo_memberships"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ngo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    member_role: Mapped[str] = mapped_column(String(40), nullable=False, default="COORDINATOR")
    membership_status: Mapped[MembershipStatus] = mapped_column(
        _enum(MembershipStatus, "membership_status_enum"),
        nullable=False,
        default=MembershipStatus.ACTIVE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    ngo: Mapped[Ngo] = relationship(back_populates="memberships")
    user: Mapped[Profile] = relationship(back_populates="ngo_memberships")

    __table_args__ = (UniqueConstraint("ngo_id", "user_id", name="uq_ngo_membership_user"),)


class NgoDocument(Base):
    __tablename__ = "ngo_documents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ngo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    extracted_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NgoCapacityWindow(Base):
    __tablename__ = "ngo_capacity_windows"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ngo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    unit_code: Mapped[UnitCode] = mapped_column(
        _enum(UnitCode, "unit_code_enum"), nullable=False, default=UnitCode.SERVINGS
    )
    total_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    current_demand: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    partial_acceptance_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_availability_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    ngo: Mapped[Ngo] = relationship(back_populates="capacity_windows")

    __table_args__ = (
        CheckConstraint("total_capacity >= 0", name="ck_cap_total_nonneg"),
        CheckConstraint("remaining_capacity >= 0", name="ck_cap_remaining_nonneg"),
        CheckConstraint("remaining_capacity <= total_capacity", name="ck_cap_rem_le_total"),
        CheckConstraint("minimum_quantity >= 1", name="ck_cap_min_pos"),
    )


class Donation(Base):
    __tablename__ = "donations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    donor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[DonationStatus] = mapped_column(
        _enum(DonationStatus, "donation_status_enum"),
        nullable=False,
        default=DonationStatus.SUBMITTED,
    )
    pickup_responsibility: Mapped[str] = mapped_column(
        String(32), nullable=False, default="NGO_OWN"
    )
    donor_safety_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    good_samaritan_ack: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pickup_ready_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pickup_deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list[DonationItem]] = relationship(
        back_populates="donation", order_by="DonationItem.id"
    )
    allocations: Mapped[list[Allocation]] = relationship(back_populates="donation")


class DonationItem(Base):
    __tablename__ = "donation_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    food_category: Mapped[str] = mapped_column(String(64), nullable=False)
    dietary_type: Mapped[str] = mapped_column(String(32), nullable=False, default="VEG")
    allergen_tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_pre_packed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fssai_license_no: Mapped[str | None] = mapped_column(String(32), nullable=True)
    batch_lot_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit_code: Mapped[UnitCode] = mapped_column(
        _enum(UnitCode, "item_unit_code_enum"), nullable=False
    )
    quantity_offered: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    thermal_regime: Mapped[ThermalRegime] = mapped_column(
        _enum(ThermalRegime, "thermal_regime_enum"), nullable=False
    )
    temp_at_submission_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    contamination_status: Mapped[ContaminationStatus] = mapped_column(
        _enum(ContaminationStatus, "contamination_status_enum"),
        nullable=False,
        default=ContaminationStatus.NO_KNOWN_CONTAMINATION,
    )
    eligibility_status: Mapped[EligibilityStatus] = mapped_column(
        _enum(EligibilityStatus, "eligibility_status_enum"),
        nullable=False,
        default=EligibilityStatus.NEEDS_HUMAN_REVIEW,
    )
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_suitable_consumption_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    donation: Mapped[Donation] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity_offered > 0", name="ck_item_qty_pos"),
        CheckConstraint("remaining_quantity >= 0", name="ck_item_rem_nonneg"),
        CheckConstraint("remaining_quantity <= quantity_offered", name="ck_item_rem_le_off"),
    )


class AllocationGroup(Base):
    """One NGO-facing offer: several item allocations with one PIN and one collector token."""

    __tablename__ = "allocation_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    donation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ngo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ngos.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    handover_pin_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    collector_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    allocations: Mapped[list[Allocation]] = relationship(back_populates="group")

    __table_args__ = (Index("ix_allocation_groups_donation_ngo", "donation_id", "ngo_id"),)


class Allocation(Base):
    __tablename__ = "allocations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("allocation_groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    donation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("donations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    donation_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("donation_items.id", ondelete="CASCADE"), nullable=False
    )
    ngo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ngos.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    capacity_window_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ngo_capacity_windows.id", ondelete="RESTRICT"),
        nullable=False,
    )
    unit_code: Mapped[UnitCode] = mapped_column(
        _enum(UnitCode, "alloc_unit_code_enum"), nullable=False
    )
    allocated_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    amended_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    received_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[AllocationStatus] = mapped_column(
        _enum(AllocationStatus, "allocation_status_enum"),
        nullable=False,
        default=AllocationStatus.OFFERED,
    )
    t_dispatch_min: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    t_pickup_min: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    t_travel_min: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    t_handover_min: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    t_total_min: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    safety_buffer_min: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    time_feasible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    handover_pin_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pickup_owner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    response_deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    donor_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    donation: Mapped[Donation] = relationship(back_populates="allocations")
    group: Mapped[AllocationGroup | None] = relationship(back_populates="allocations")
    custody_checkpoints: Mapped[list[CustodyCheckpoint]] = relationship(
        back_populates="allocation", order_by="CustodyCheckpoint.recorded_at"
    )

    __table_args__ = (
        CheckConstraint("allocated_quantity > 0", name="ck_alloc_qty_pos"),
        Index("ix_allocations_status_deadline", "status", "response_deadline_at"),
    )


class CustodyCheckpoint(Base):
    __tablename__ = "custody_checkpoints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("allocations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[CustodyStage] = mapped_column(
        _enum(CustodyStage, "custody_stage_enum"), nullable=False
    )
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    reading_source: Mapped[ReadingSource] = mapped_column(
        _enum(ReadingSource, "reading_source_enum"), nullable=False
    )
    packaging_condition: Mapped[str | None] = mapped_column(String(120), nullable=True)
    transport_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    allocation: Mapped[Allocation] = relationship(back_populates="custody_checkpoints")


class DistributionReport(Base):
    __tablename__ = "distribution_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    allocation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("allocations.id", ondelete="CASCADE"), unique=True
    )
    ngo_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    distributed_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unaccounted_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disposition_code: Mapped[str] = mapped_column(
        String(64), nullable=False, default="DISTRIBUTED_TO_BENEFICIARIES"
    )
    distribution_location: Mapped[str] = mapped_column(String(200), nullable=False)
    distributed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    review_status: Mapped[EvidenceReviewStatus] = mapped_column(
        _enum(EvidenceReviewStatus, "evidence_review_enum"),
        nullable=False,
        default=EvidenceReviewStatus.SUBMITTED,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("distributed_quantity >= 0", name="ck_dist_qty_nonneg"),
        CheckConstraint("unaccounted_quantity >= 0", name="ck_unacc_qty_nonneg"),
    )


class EvidenceAttachment(Base):
    __tablename__ = "evidence_attachments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_type: Mapped[str] = mapped_column(String(40), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    storage_bucket: Mapped[str] = mapped_column(String(80), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuthOtpChallenge(Base):
    """Short-lived hashed email OTP challenge for passwordless sign-in and signup."""

    __tablename__ = "auth_otp_challenges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    reason_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    route_key: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("actor_id", "route_key", "idempotency_key", name="uq_idempotency_key"),
    )


class OperationalException(Base):
    __tablename__ = "operational_exceptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    severity: Mapped[str] = mapped_column(String(8), nullable=False, default="P1")
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN")
    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AiRun(Base):
    __tablename__ = "ai_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    capability: Mapped[AiCapability] = mapped_column(
        _enum(AiCapability, "ai_capability_enum"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    injection_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
