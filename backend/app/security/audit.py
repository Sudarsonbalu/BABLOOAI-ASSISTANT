"""Immutable security and execution audit logging."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import AuditLog


async def record_audit_event(
    db: AsyncSession,
    *,
    event_type: str,
    actor_device_id: str,
    outcome: str,
    target_device_id: str | None = None,
    action_name: str | None = None,
    risk_level: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit log record and flush it."""
    entry = AuditLog(
        event_type=event_type,
        actor_device_id=actor_device_id,
        target_device_id=target_device_id,
        action_name=action_name,
        risk_level=risk_level,
        outcome=outcome,
        details=details or {},
    )
    db.add(entry)
    await db.flush()
    return entry


async def list_audit_logs(
    db: AsyncSession,
    *,
    limit: int = 50,
    actor_device_id: str | None = None,
) -> list[AuditLog]:
    """Return recent audit log entries ordered newest-first."""
    stmt = select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)
    if actor_device_id:
        stmt = stmt.where(AuditLog.actor_device_id == actor_device_id)
    result = await db.execute(stmt)
    return list(result.scalars().all())
