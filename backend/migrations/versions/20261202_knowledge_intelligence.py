"""Autonomous Knowledge Intelligence schema

Revision ID: 20261202_knowledge
Revises: 06132203c04f
Create Date: 2026-12-02 12:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261202_knowledge"
down_revision = "06132203c04f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_categories",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("parent_id", sa.String(64), sa.ForeignKey("knowledge_categories.id"), nullable=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("auto_suggested", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_categories_slug", "knowledge_categories", ["slug"], unique=True)
    op.create_index("ix_knowledge_categories_parent_id", "knowledge_categories", ["parent_id"])

    op.create_table(
        "knowledge_items",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("category_slug", sa.String(120), nullable=False, server_default="general-knowledge"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("normalized_url", sa.String(1024), nullable=False, unique=True),
        sa.Column("publisher", sa.String(160), nullable=False, server_default="Unknown"),
        sa.Column("published_at", sa.String(64), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reliability_status", sa.String(40), nullable=False, server_default="unverified"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding_ref", sa.JSON(), nullable=False),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("related_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_items_title", "knowledge_items", ["title"])
    op.create_index("ix_knowledge_items_topic", "knowledge_items", ["topic"])
    op.create_index("ix_knowledge_items_category_slug", "knowledge_items", ["category_slug"])
    op.create_index("ix_knowledge_items_normalized_url", "knowledge_items", ["normalized_url"], unique=True)
    op.create_index("ix_knowledge_items_content_hash", "knowledge_items", ["content_hash"])
    op.create_index("ix_knowledge_category_status", "knowledge_items", ["category_slug", "status"])

    op.create_table(
        "knowledge_relations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("source_id", sa.String(64), sa.ForeignKey("knowledge_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_id", sa.String(64), sa.ForeignKey("knowledge_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(40), nullable=False, server_default="related"),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "knowledge_tasks",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("topic", sa.String(200), nullable=False),
        sa.Column("task_type", sa.String(32), nullable=False, server_default="learn"),
        sa.Column("schedule_mode", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("result_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "personal_knowledge_profiles",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("owner_device_id", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False, server_default=""),
        sa.Column("preferred_language", sa.String(32), nullable=False, server_default="auto"),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("professional_profile", sa.Text(), nullable=False, server_default=""),
        sa.Column("projects", sa.JSON(), nullable=False),
        sa.Column("learning_goals", sa.JSON(), nullable=False),
        sa.Column("preferences", sa.JSON(), nullable=False),
        sa.Column("user_facts", sa.JSON(), nullable=False),
        sa.Column("consent_granted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("personal_knowledge_profiles")
    op.drop_table("knowledge_tasks")
    op.drop_table("knowledge_relations")
    op.drop_table("knowledge_items")
    op.drop_table("knowledge_categories")
