"""Add allocation_groups table for grouped NGO offers with shared PIN and collector token.

Revision ID: 20261218_0003
Revises: 20261217_0002
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261218_0003"
down_revision: str | None = "20261217_0002"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "allocation_groups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "donation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("donations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "ngo_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ngos.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("handover_pin_hash", sa.String(length=128), nullable=False),
        sa.Column("collector_token", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_allocation_groups_donation_id", "allocation_groups", ["donation_id"])
    op.create_index("ix_allocation_groups_ngo_id", "allocation_groups", ["ngo_id"])
    op.create_index(
        "ix_allocation_groups_donation_ngo", "allocation_groups", ["donation_id", "ngo_id"]
    )

    op.add_column(
        "allocations",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_allocations_group_id",
        "allocations",
        "allocation_groups",
        ["group_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_allocations_group_id", "allocations", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_allocations_group_id", table_name="allocations")
    op.drop_constraint("fk_allocations_group_id", "allocations", type_="foreignkey")
    op.drop_column("allocations", "group_id")
    op.drop_index("ix_allocation_groups_donation_ngo", table_name="allocation_groups")
    op.drop_index("ix_allocation_groups_ngo_id", table_name="allocation_groups")
    op.drop_index("ix_allocation_groups_donation_id", table_name="allocation_groups")
    op.drop_table("allocation_groups")
