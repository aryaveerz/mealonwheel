"""Initial PostgreSQL schema for MealOnWheel (EN2-47).

Revision ID: 20261217_0001
Revises:
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_0001"
down_revision: str | None = None
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("display_name", sa.String(160), nullable=False),
        sa.Column("primary_role", sa.String(64), nullable=False),
        sa.Column("account_status", sa.String(64), nullable=False, server_default="ACTIVE"),
        sa.Column("email", sa.String(255), nullable=True, unique=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "locations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_type", sa.String(32), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("address_line_1", sa.String(255), nullable=False),
        sa.Column("locality", sa.String(120), nullable=False),
        sa.Column("city", sa.String(80), nullable=False),
        sa.Column("state", sa.String(80), nullable=False),
        sa.Column("postal_code", sa.String(20), nullable=False),
        sa.Column("latitude", sa.Float, nullable=True),
        sa.Column("longitude", sa.Float, nullable=True),
        sa.Column("location_precision", sa.String(32), nullable=False, server_default="EXACT"),
        sa.Column("is_primary", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_locations_owner_id", "locations", ["owner_id"])

    op.create_table(
        "donor_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id", ondelete="CASCADE"), unique=True),
        sa.Column("donor_type", sa.String(64), nullable=False, server_default="INDIVIDUAL"),
        sa.Column("business_name", sa.String(180), nullable=True),
        sa.Column("business_type", sa.String(80), nullable=True),
        sa.Column("authorised_contact_role", sa.String(80), nullable=True),
        sa.Column("default_location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("locations.id", ondelete="SET NULL"), nullable=True),
    )

    op.create_table(
        "ngos",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("legal_name", sa.String(200), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("legal_form", sa.String(80), nullable=True),
        sa.Column("recipient_type", sa.String(64), nullable=False, server_default="NGO_SHELTER"),
        sa.Column("operator_name", sa.String(160), nullable=True),
        sa.Column("accessibility_notes", sa.Text, nullable=True),
        sa.Column("temp_monitoring_capability", sa.String(64), nullable=False, server_default="MANUAL_PROBE"),
        sa.Column("operating_hours", postgresql.JSONB, nullable=True),
        sa.Column("maintenance_responsibility", sa.String(200), nullable=True),
        sa.Column("registration_authority", sa.String(120), nullable=True),
        sa.Column("registration_number", sa.String(120), nullable=True),
        sa.Column("verification_status", sa.String(64), nullable=False, server_default="APPLICATION_DRAFT"),
        sa.Column("operational_status", sa.String(64), nullable=False, server_default="ACTIVE"),
        sa.Column("operating_area", postgresql.JSONB, nullable=True),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("locations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("food_categories_accepted", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("collection_availability", postgresql.JSONB, nullable=True),
        sa.Column("collection_capability", sa.String(64), nullable=False, server_default="NGO_OWN_VEHICLE"),
        sa.Column("storage_capability", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("capabilities", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("max_service_radius_km", sa.Float, nullable=False, server_default="15.0"),
        sa.Column("current_demand", sa.Integer, nullable=False, server_default="0"),
        sa.Column("available_intake_capacity", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_availability_updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("current_demand >= 0", name="ck_ngos_current_demand_nonneg"),
        sa.CheckConstraint("available_intake_capacity >= 0", name="ck_ngos_avail_cap_nonneg"),
    )
    op.create_index("ix_ngos_status_type", "ngos", ["verification_status", "operational_status", "recipient_type"])

    op.create_table(
        "ngo_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ngo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_role", sa.String(40), nullable=False, server_default="COORDINATOR"),
        sa.Column("membership_status", sa.String(64), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ngo_id", "user_id", name="uq_ngo_membership_user"),
    )

    op.create_table(
        "ngo_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ngo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(64), nullable=False),
        sa.Column("storage_path", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extraction_status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("extracted_summary", postgresql.JSONB, nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ngo_documents_ngo_id", "ngo_documents", ["ngo_id"])

    op.create_table(
        "ngo_capacity_windows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ngo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ngos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("unit_code", sa.String(64), nullable=False, server_default="SERVINGS"),
        sa.Column("total_capacity", sa.Integer, nullable=False),
        sa.Column("remaining_capacity", sa.Integer, nullable=False),
        sa.Column("minimum_quantity", sa.Integer, nullable=False, server_default="1"),
        sa.Column("current_demand", sa.Integer, nullable=False, server_default="0"),
        sa.Column("partial_acceptance_allowed", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_availability_updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.CheckConstraint("total_capacity >= 0", name="ck_cap_total_nonneg"),
        sa.CheckConstraint("remaining_capacity >= 0", name="ck_cap_remaining_nonneg"),
        sa.CheckConstraint("remaining_capacity <= total_capacity", name="ck_cap_rem_le_total"),
        sa.CheckConstraint("minimum_quantity >= 1", name="ck_cap_min_pos"),
    )
    op.create_index("ix_ngo_capacity_windows_ngo_id", "ngo_capacity_windows", ["ngo_id"])

    op.create_table(
        "donations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("reference_code", sa.String(32), nullable=False, unique=True),
        sa.Column("donor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(64), nullable=False, server_default="SUBMITTED"),
        sa.Column("pickup_responsibility", sa.String(32), nullable=False, server_default="NGO_OWN"),
        sa.Column("donor_safety_confirmed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("good_samaritan_ack", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("pickup_ready_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pickup_deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "donation_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("donation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("donations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("food_category", sa.String(64), nullable=False),
        sa.Column("dietary_type", sa.String(32), nullable=False, server_default="VEG"),
        sa.Column("allergen_tags", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("is_pre_packed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("fssai_license_no", sa.String(32), nullable=True),
        sa.Column("batch_lot_no", sa.String(64), nullable=True),
        sa.Column("unit_code", sa.String(64), nullable=False),
        sa.Column("quantity_offered", sa.Integer, nullable=False),
        sa.Column("remaining_quantity", sa.Integer, nullable=False),
        sa.Column("thermal_regime", sa.String(64), nullable=False),
        sa.Column("temp_at_submission_c", sa.Float, nullable=True),
        sa.Column("contamination_status", sa.String(64), nullable=False, server_default="NO_KNOWN_CONTAMINATION"),
        sa.Column("eligibility_status", sa.String(64), nullable=False, server_default="NEEDS_HUMAN_REVIEW"),
        sa.Column("prepared_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_suitable_consumption_time", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity_offered > 0", name="ck_item_qty_pos"),
        sa.CheckConstraint("remaining_quantity >= 0", name="ck_item_rem_nonneg"),
        sa.CheckConstraint("remaining_quantity <= quantity_offered", name="ck_item_rem_le_off"),
    )
    op.create_index("ix_donation_items_donation_id", "donation_items", ["donation_id"])

    op.create_table(
        "allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("donation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("donations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("donation_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("donation_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ngo_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ngos.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("capacity_window_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ngo_capacity_windows.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("unit_code", sa.String(64), nullable=False),
        sa.Column("allocated_quantity", sa.Integer, nullable=False),
        sa.Column("amended_quantity", sa.Integer, nullable=True),
        sa.Column("received_quantity", sa.Integer, nullable=True),
        sa.Column("status", sa.String(64), nullable=False, server_default="OFFERED"),
        sa.Column("t_dispatch_min", sa.Integer, nullable=False, server_default="10"),
        sa.Column("t_pickup_min", sa.Integer, nullable=False, server_default="15"),
        sa.Column("t_travel_min", sa.Integer, nullable=False, server_default="15"),
        sa.Column("t_handover_min", sa.Integer, nullable=False, server_default="10"),
        sa.Column("t_total_min", sa.Integer, nullable=False, server_default="50"),
        sa.Column("safety_buffer_min", sa.Integer, nullable=False, server_default="15"),
        sa.Column("time_feasible", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("handover_pin_hash", sa.String(128), nullable=True),
        sa.Column("pickup_owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("response_deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("donor_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("allocated_quantity > 0", name="ck_alloc_qty_pos"),
    )
    op.create_index("ix_allocations_donation_id", "allocations", ["donation_id"])
    op.create_index("ix_allocations_ngo_id", "allocations", ["ngo_id"])
    op.create_index("ix_allocations_status_deadline", "allocations", ["status", "response_deadline_at"])

    op.create_table(
        "custody_checkpoints",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("allocations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(64), nullable=False),
        sa.Column("temperature_c", sa.Float, nullable=True),
        sa.Column("reading_source", sa.String(64), nullable=False),
        sa.Column("packaging_condition", sa.String(120), nullable=True),
        sa.Column("transport_mode", sa.String(64), nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_custody_checkpoints_allocation_id", "custody_checkpoints", ["allocation_id"])

    op.create_table(
        "distribution_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("allocations.id", ondelete="CASCADE"), unique=True),
        sa.Column("ngo_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("distributed_quantity", sa.Integer, nullable=False),
        sa.Column("unaccounted_quantity", sa.Integer, nullable=False, server_default="0"),
        sa.Column("disposition_code", sa.String(64), nullable=False, server_default="DISTRIBUTED_TO_BENEFICIARIES"),
        sa.Column("distribution_location", sa.String(200), nullable=False),
        sa.Column("distributed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_status", sa.String(64), nullable=False, server_default="SUBMITTED"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("distributed_quantity >= 0", name="ck_dist_qty_nonneg"),
        sa.CheckConstraint("unaccounted_quantity >= 0", name="ck_unacc_qty_nonneg"),
    )

    op.create_table(
        "evidence_attachments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_type", sa.String(40), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_bucket", sa.String(80), nullable=False),
        sa.Column("storage_path", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer, nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_evidence_attachments_owner_id", "evidence_attachments", ["owner_id"])

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("resource_type", sa.String(40), nullable=True),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(32), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason_code", sa.String(80), nullable=True),
        sa.Column("details", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource_id", "audit_logs", ["resource_id"])

    op.create_table(
        "idempotency_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("route_key", sa.String(120), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response_status", sa.Integer, nullable=False),
        sa.Column("response_body", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("actor_id", "route_key", "idempotency_key", name="uq_idempotency_key"),
    )

    op.create_table(
        "operational_exceptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("reference_code", sa.String(32), nullable=False, unique=True),
        sa.Column("severity", sa.String(8), nullable=False, server_default="P1"),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("resolution_notes", sa.Text, nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_operational_exceptions_resource_id", "operational_exceptions", ["resource_id"])

    op.create_table(
        "ai_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("capability", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=False),
        sa.Column("schema_valid", sa.Boolean, nullable=False),
        sa.Column("fallback_used", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("injection_detected", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    for tbl in (
        "ai_runs",
        "operational_exceptions",
        "idempotency_keys",
        "audit_logs",
        "notifications",
        "evidence_attachments",
        "distribution_reports",
        "custody_checkpoints",
        "allocations",
        "donation_items",
        "donations",
        "ngo_capacity_windows",
        "ngo_documents",
        "ngo_memberships",
        "ngos",
        "donor_profiles",
        "locations",
        "profiles",
    ):
        op.drop_table(tbl)
