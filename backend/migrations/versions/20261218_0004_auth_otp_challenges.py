"""Add auth_otp_challenges table for Brevo email OTP sign-in and signup.

Revision ID: 20261218_0004
Revises: 20261218_0003
Create Date: 2026-12-18
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261218_0004"
down_revision: str | None = "20261218_0003"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "auth_otp_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_auth_otp_challenges_email", "auth_otp_challenges", ["email"])
    op.create_index(
        "ix_auth_otp_challenges_email_created",
        "auth_otp_challenges",
        ["email", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_auth_otp_challenges_email_created", table_name="auth_otp_challenges")
    op.drop_index("ix_auth_otp_challenges_email", table_name="auth_otp_challenges")
    op.drop_table("auth_otp_challenges")
