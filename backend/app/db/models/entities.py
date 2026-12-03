"""Portable SQLAlchemy 2.0 ORM entities (SQLite & PostgreSQL compatible)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    """Generate a prefixed unique identifier."""
    return f"{prefix}_{uuid4().hex[:20]}"


class Device(Base):
    """Registered client node (Windows Desktop, Android Mobile, or Web)."""

    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # windows|android|web
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    granted_scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PairingCode(Base):
    """Short-lived one-time pairing code for registering a new device."""

    __tablename__ = "pairing_codes"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ActionConfirmation(Base):
    """Two-phase confirmation gate for medium/high-risk OS or data actions."""

    __tablename__ = "action_confirmations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("conf"))
    command_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action_name: Mapped[str] = mapped_column(String(128), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)  # low|medium|high|critical
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending|approved|denied|expired|executed
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    """Immutable audit trail for security decisions, confirmations, and executions."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(32), nullable=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)  # allowed|denied|pending|verified|failed
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class MemoryItem(Base):
    """User-controlled persistent memory entry."""

    __tablename__ = "memory_items"
    __table_args__ = (
        Index("ix_memory_scope_category", "scope", "category"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mem"))
    scope: Mapped[str] = mapped_column(String(64), default="global", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="fact", nullable=False)
    key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    retention_policy: Mapped[str] = mapped_column(String(32), default="persistent", nullable=False)
    source_device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class KnowledgeCategory(Base):
    """Hierarchical knowledge taxonomy node."""

    __tablename__ = "knowledge_categories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("kcat"))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    parent_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("knowledge_categories.id"), nullable=True, index=True
    )
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    auto_suggested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class KnowledgeItem(Base):
    """Structured, verified, deduplicated world/domain knowledge record."""

    __tablename__ = "knowledge_items"
    __table_args__ = (
        Index("ix_knowledge_category_status", "category_slug", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("know"))
    title: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    category_slug: Mapped[str] = mapped_column(String(120), default="general-knowledge", nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    facts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    normalized_url: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False, index=True)
    publisher: Mapped[str] = mapped_column(String(160), default="Unknown", nullable=False)
    published_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reliability_status: Mapped[str] = mapped_column(
        String(40), default="unverified", nullable=False, index=True
    )  # verified_multi_source|verified_single_source|conflicting|unverified|outdated
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    embedding_ref: Mapped[list[float]] = mapped_column(JSON, default=list, nullable=False)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    related_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # active|outdated|archived
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class KnowledgeRelation(Base):
    """Graph relationship connecting concepts, hierarchies, prerequisites, and contradictions."""

    __tablename__ = "knowledge_relations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("krel"))
    source_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("knowledge_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_type: Mapped[str] = mapped_column(
        String(40), default="related", nullable=False, index=True
    )  # related|hierarchy|prerequisite|contradiction|discovery|gap
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class KnowledgeTask(Base):
    """Persistent autonomous knowledge acquisition/update task queue."""

    __tablename__ = "knowledge_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ktask"))
    topic: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    task_type: Mapped[str] = mapped_column(String(32), default="learn", nullable=False)  # discover|learn|update|verify
    schedule_mode: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual|daily|weekly|topic
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending|running|completed|paused|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class PersonalKnowledgeProfile(Base):
    """Strictly isolated per-user/device personal knowledge profile (requires consent)."""

    __tablename__ = "personal_knowledge_profiles"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pkp"))
    owner_device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    interests: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    professional_profile: Mapped[str] = mapped_column(Text, default="", nullable=False)
    projects: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    learning_goals: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    user_facts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    consent_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class DevicePermission(Base):
    """OS-level permission state reported by a paired mobile device."""

    __tablename__ = "device_permissions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("perm"))
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False, index=True)
    permission_key: Mapped[str] = mapped_column(String(96), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # granted|denied|restricted|not_applicable
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class MobileNotification(Base):
    """Explicitly permitted mobile notification metadata (minimized privacy footprint)."""

    __tablename__ = "mobile_notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("notif"))
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False, index=True)
    notification_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    package_name: Mapped[str] = mapped_column(String(160), nullable=False)
    app_name: Mapped[str] = mapped_column(String(120), nullable=False)
    sender: Mapped[str] = mapped_column(String(160), nullable=False)
    preview: Mapped[str] = mapped_column(Text, nullable=False)
    can_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MobileApp(Base):
    """Launchable application catalog reported by a paired mobile device."""

    __tablename__ = "mobile_apps"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mapp"))
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False, index=True)
    package_or_scheme: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_supported_priority: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ConversationTurn(Base):
    """Short-term conversation history per session for Core context."""

    __tablename__ = "conversation_turns"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("turn"))
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user|assistant|system
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class CredentialEntry(Base):
    """Encrypted credential storage for third-party connectors and provider keys."""

    __tablename__ = "credential_entries"

    name: Mapped[str] = mapped_column(String(128), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_secret: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class ReasoningDecision(Base):
    """Persisted Decision Intelligence record (options, trade-offs, risks, recommendation)."""

    __tablename__ = "reasoning_decisions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dec"))
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False, index=True)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(40), default="decision", nullable=False, index=True
    )  # decision|problem_solving|planning|troubleshooting|research
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    recommended_option: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verified_facts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    uncertainties: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    outcome_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ReasoningPlan(Base):
    """Dependency-aware multi-step task plan linked to Decision Intelligence."""

    __tablename__ = "reasoning_plans"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rplan"))
    decision_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("reasoning_decisions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), ForeignKey("devices.id"), nullable=False, index=True)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="planned", nullable=False, index=True
    )  # planned|running|completed|failed|stopped
    current_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    emergency_stopped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
