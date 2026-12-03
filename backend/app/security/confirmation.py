"""Two-phase confirmation manager for medium/high/critical actions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import ActionConfirmation, utc_now
from app.security.audit import record_audit_event


async def create_confirmation(
    db: AsyncSession,
    *,
    command_id: str,
    source_device_id: str,
    target_device_id: str,
    action_name: str,
    parameters: dict[str, Any],
    risk_level: str,
    ttl_seconds: int = 300,
) -> ActionConfirmation:
    """Create a pending confirmation request with an expiration window."""
    confirmation = ActionConfirmation(
        command_id=command_id,
        source_device_id=source_device_id,
        target_device_id=target_device_id,
        action_name=action_name,
        parameters=parameters,
        risk_level=risk_level,
        status="pending",
        expires_at=utc_now() + timedelta(seconds=ttl_seconds),
    )
    db.add(confirmation)
    await db.flush()
    await record_audit_event(
        db,
        event_type="confirmation.created",
        actor_device_id=source_device_id,
        target_device_id=target_device_id,
        action_name=action_name,
        risk_level=risk_level,
        outcome="pending",
        details={"confirmation_id": confirmation.id, "command_id": command_id},
    )
    await db.commit()
    return confirmation


async def list_pending_confirmations(db: AsyncSession) -> list[ActionConfirmation]:
    """Return all currently pending, non-expired confirmations."""
    now = utc_now()
    stmt = select(ActionConfirmation).where(ActionConfirmation.status == "pending")
    result = await db.execute(stmt)
    items = list(result.scalars().all())
    active: list[ActionConfirmation] = []
    dirty = False
    for item in items:
        exp = item.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            item.status = "expired"
            item.resolved_at = now
            dirty = True
        else:
            active.append(item)
    if dirty:
        await db.commit()
    return active


async def resolve_confirmation(
    db: AsyncSession,
    *,
    confirmation_id: str,
    decision: str,
    actor_device_id: str,
    reason: str | None = None,
) -> ActionConfirmation | None:
    """Approve or deny a pending confirmation request."""
    stmt = select(ActionConfirmation).where(ActionConfirmation.id == confirmation_id)
    result = await db.execute(stmt)
    confirmation = result.scalar_one_or_none()
    if confirmation is None:
        return None

    now = utc_now()
    exp = confirmation.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)

    if confirmation.status != "pending":
        return confirmation

    if exp <= now:
        confirmation.status = "expired"
        confirmation.resolved_at = now
        await db.commit()
        return confirmation

    confirmation.status = "approved" if decision == "approve" else "denied"
    confirmation.decision_reason = reason
    confirmation.resolved_at = now

    await record_audit_event(
        db,
        event_type="confirmation.resolved",
        actor_device_id=actor_device_id,
        target_device_id=confirmation.target_device_id,
        action_name=confirmation.action_name,
        risk_level=confirmation.risk_level,
        outcome="allowed" if confirmation.status == "approved" else "denied",
        details={"confirmation_id": confirmation.id, "reason": reason},
    )
    await db.commit()
    return confirmation
