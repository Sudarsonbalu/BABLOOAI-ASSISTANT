"""Phase 2 Advanced Reasoning & Decision Intelligence tables

Revision ID: 20261202_phase2_reasoning
Revises: 20261202_knowledge
Create Date: 2026-12-02 13:45:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261202_phase2_reasoning"
down_revision = "20261202_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reasoning_decisions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("device_id", sa.String(64), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False, server_default="decision"),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("recommended_option", sa.String(240), nullable=False, server_default=""),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("verified_facts", sa.JSON(), nullable=False),
        sa.Column("assumptions", sa.JSON(), nullable=False),
        sa.Column("uncertainties", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("outcome_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reasoning_decisions_session_id", "reasoning_decisions", ["session_id"])
    op.create_index("ix_reasoning_decisions_device_id", "reasoning_decisions", ["device_id"])

    op.create_table(
        "reasoning_plans",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "decision_id",
            sa.String(64),
            sa.ForeignKey("reasoning_decisions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("device_id", sa.String(64), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="planned"),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("emergency_stopped", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reasoning_plans_session_id", "reasoning_plans", ["session_id"])
    op.create_index("ix_reasoning_plans_device_id", "reasoning_plans", ["device_id"])


def downgrade() -> None:
    op.drop_table("reasoning_plans")
    op.drop_table("reasoning_decisions")
