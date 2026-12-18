"""Add partial Postgres indexes for matching and 30s offer-expiry sweeper.

Revision ID: 20261217_0002
Revises: 20261217_0001
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "20261217_0002"
down_revision: str | None = "20261217_0001"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_allocations_offered_deadline",
        "allocations",
        ["response_deadline_at"],
        postgresql_where=sa.text("status = 'OFFERED'"),
    )
    op.create_index(
        "ix_ngos_verified_active_cap",
        "ngos",
        ["recipient_type", "available_intake_capacity"],
        postgresql_where=sa.text(
            "verification_status = 'VERIFIED' AND operational_status = 'ACTIVE'"
        ),
    )


def downgrade() -> None:
    op.drop_index("ix_ngos_verified_active_cap", table_name="ngos")
    op.drop_index("ix_allocations_offered_deadline", table_name="allocations")
