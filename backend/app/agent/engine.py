"""Autonomous task execution engine for BABLOO Phase 4."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.planner import diagnose_unplanned_command
from app.agent.state import AgentStep, AgentTask, _iso_now
from app.agent.verifier import ExecutionVerifier
from app.db.models.entities import Device
from app.memory.store import create_memory, search_memories
from app.security.audit import record_audit_event
from app.security.autonomy import evaluate_autonomy_gate, get_autonomy_state
from app.security.confirmation import create_confirmation
from app.security.permissions import check_permission
from app.ws.manager import ws_manager


def _format_search_summary(query: str, evidence: dict[str, Any]) -> str:
    """Format browser search evidence into a clean text document."""
    lines = [
        f"BABLOO Research Summary: {query}",
        "=" * 48,
    ]
    summary = evidence.get("summary")
    if summary:
        lines.append("")
        lines.append(str(summary))

    results = evidence.get("results") or evidence.get("items") or []
    if isinstance(results, list) and results:
        lines.append("")
        lines.append("Key Results:")
        for idx, item in enumerate(results, start=1):
            if isinstance(item, dict):
                title = item.get("title") or item.get("text") or "Result"
                url = item.get("url") or ""
                snippet = item.get("snippet") or item.get("description") or ""
                lines.append(f"{idx}. {title}")
                if snippet:
                    lines.append(f"   {snippet}")
                if url:
                    lines.append(f"   Source: {url}")
            else:
                lines.append(f"{idx}. {item}")

    if evidence.get("url"):
        lines.append("")
        lines.append(f"Browser URL: {evidence['url']}")

    if len(lines) <= 2:
        lines.append("")
        lines.append(f"Search executed for '{query}' in browser.")

    return "\n".join(lines) + "\n"


def _interpolate_parameters(parameters: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    for key, value in parameters.items():
        if isinstance(value, str):
            updated = value
            if "{{last_search_summary}}" in updated:
                replacement = str(
                    context.get("last_search_summary")
                    or "BABLOO Search Summary\nNo search summary was captured.\n"
                )
                updated = updated.replace("{{last_search_summary}}", replacement)
            if "{{last_youtube_video_id}}" in updated:
                updated = updated.replace(
                    "{{last_youtube_video_id}}", str(context.get("last_youtube_video_id") or "")
                )
            if "{{last_youtube_video_title}}" in updated:
                updated = updated.replace(
                    "{{last_youtube_video_title}}",
                    str(context.get("last_youtube_video_title") or ""),
                )
            resolved[key] = updated
        else:
            resolved[key] = value
    return resolved


class AgentEngine:
    """Executes planned AgentTasks with security gates, verification, retries, and audit logs."""

    def __init__(self, verifier: ExecutionVerifier | None = None) -> None:
        self.verifier = verifier or ExecutionVerifier()

    async def _resolve_windows_device(self, db: AsyncSession, preferred_id: str | None) -> str | None:
        # Use the preferred device only when it is an active Windows agent
        # with a live WebSocket connection.
        if preferred_id:
            stmt = select(Device).where(
                Device.id == preferred_id,
                Device.platform == "windows",
                Device.is_active.is_(True),
            )
            result = await db.execute(stmt)
            preferred = result.scalar_one_or_none()
            if preferred and ws_manager.is_connected(preferred.id):
                return preferred.id

        # Otherwise find the most recently seen connected Windows agent.
        stmt = (
            select(Device)
            .where(Device.platform == "windows", Device.is_active.is_(True))
            .order_by(Device.last_seen_at.desc())
        )
        result = await db.execute(stmt)
        devices = list(result.scalars().all())

        for device in devices:
            if ws_manager.is_connected(device.id):
                return device.id

        # Never return a stale/offline device ID.
        return None

    async def execute_task(
        self,
        db: AsyncSession,
        task: AgentTask,
        *,
        source_device_id: str = "agent-workspace",
        granted_scopes: list[str] | None = None,
    ) -> AgentTask:
        """Run all steps in an AgentTask sequentially with verification and safety gates."""
        if task.cancel_requested:
            task.status = "stopped"
            task.completed_at = _iso_now()
            return task

        if not task.steps:
            task.status = "failed"
            task.error = diagnose_unplanned_command(task.goal)
            task.completed_at = _iso_now()
            task.add_log("error", task.error)
            return task

        scopes = (
            list(granted_scopes)
            if granted_scopes is not None
            else ["command:execute", "device:read", "desktop:control", "memory:read", "memory:write"]
        )
        task.status = "running"
        task.add_log("info", "Starting autonomous task execution.")

        needs_windows = any(step.action_name.startswith("desktop.") for step in task.steps)
        target_device_id = task.target_device_id
        if needs_windows and not target_device_id:
            target_device_id = await self._resolve_windows_device(db, None)
            task.target_device_id = target_device_id

        for step in task.steps:
            if step.status == "completed":
                continue
            if task.cancel_requested:
                task.status = "stopped"
                task.completed_at = _iso_now()
                for pending in task.steps:
                    if pending.status in {"pending", "running"}:
                        pending.status = "cancelled"
                        pending.completed_at = _iso_now()
                task.add_log("warning", "Execution halted by stop request.")
                return task

            # Verify dependencies succeeded
            unmet = [
                dep for dep in step.depends_on
                if dep < 0 or dep >= len(task.steps) or task.steps[dep].status != "completed"
            ]
            if unmet:
                step.status = "skipped"
                step.error = f"Skipped because prerequisite step(s) {unmet} did not complete."
                step.completed_at = _iso_now()
                task.add_log("warning", step.error, step.index)
                continue

            autonomy_state = get_autonomy_state()
            if autonomy_state.emergency_halted:
                reason = "Emergency halt is active; autonomous execution blocked."
                step.status = "failed"
                step.error = reason
                step.completed_at = _iso_now()
                task.status = "failed"
                task.error = reason
                task.completed_at = _iso_now()
                task.add_log("error", reason, step.index)
                await record_audit_event(
                    db,
                    event_type="agent.step.blocked",
                    actor_device_id=source_device_id,
                    target_device_id=target_device_id,
                    action_name=step.action_name,
                    outcome="blocked",
                    details={"task_id": task.task_id, "step_index": step.index, "reason": reason},
                )
                return task

            target_platform = "windows" if step.action_name.startswith("desktop.") else "backend"
            allowed, perm_reason, policy = check_permission(scopes, step.action_name, target_platform)
            if not allowed or policy is None:
                step.status = "failed"
                step.error = perm_reason
                step.completed_at = _iso_now()
                task.status = "failed"
                task.error = perm_reason
                task.completed_at = _iso_now()
                task.add_log("error", f"Permission denied: {perm_reason}", step.index)
                await record_audit_event(
                    db,
                    event_type="agent.step.denied",
                    actor_device_id=source_device_id,
                    target_device_id=target_device_id,
                    action_name=step.action_name,
                    outcome="denied",
                    details={"task_id": task.task_id, "step_index": step.index, "reason": perm_reason},
                )
                return task

            params = _interpolate_parameters(step.parameters, task.context)
            allowed_to_proceed, needs_confirm, gate_reason = evaluate_autonomy_gate(
                policy, params, state=autonomy_state
            )

            if not allowed_to_proceed:
                step.status = "failed"
                step.error = gate_reason
                step.completed_at = _iso_now()
                task.status = "failed"
                task.error = gate_reason
                task.completed_at = _iso_now()
                task.add_log("error", f"Blocked by autonomy policy: {gate_reason}", step.index)
                await record_audit_event(
                    db,
                    event_type="agent.step.blocked",
                    actor_device_id=source_device_id,
                    target_device_id=target_device_id,
                    action_name=step.action_name,
                    risk_level=policy.risk_level.value,
                    outcome="blocked",
                    details={"task_id": task.task_id, "step_index": step.index, "reason": gate_reason},
                )
                return task

            if needs_confirm:
                confirmation = await create_confirmation(
                    db,
                    command_id=task.task_id,
                    source_device_id=source_device_id,
                    target_device_id=target_device_id or "windows",
                    action_name=step.action_name,
                    parameters=params,
                    risk_level=policy.risk_level.value,
                )
                step.status = "awaiting_confirmation"
                step.confirmation_id = confirmation.id
                task.status = "awaiting_confirmation"
                task.add_log("warning", f"Awaiting confirmation: {gate_reason}", step.index)
                await record_audit_event(
                    db,
                    event_type="agent.step.awaiting_confirmation",
                    actor_device_id=source_device_id,
                    target_device_id=target_device_id,
                    action_name=step.action_name,
                    risk_level=policy.risk_level.value,
                    outcome="awaiting_confirmation",
                    details={
                        "task_id": task.task_id,
                        "step_index": step.index,
                        "confirmation_id": confirmation.id,
                        "reason": gate_reason,
                    },
                )
                return task

            if target_platform == "windows" and not target_device_id:
                err = "No paired Windows desktop agent is available to execute desktop actions."
                step.status = "failed"
                step.error = err
                step.completed_at = _iso_now()
                task.status = "failed"
                task.error = err
                task.completed_at = _iso_now()
                task.add_log("error", err, step.index)
                return task

            step.status = "running"
            step.started_at = _iso_now()
            task.add_log("info", f"Executing step {step.index + 1}: {step.title}", step.index)

            max_attempts = 2 if step.idempotent else 1
            for attempt in range(1, max_attempts + 1):
                if task.cancel_requested:
                    task.status = "stopped"
                    step.status = "cancelled"
                    step.completed_at = _iso_now()
                    task.completed_at = _iso_now()
                    task.add_log("warning", "Task stopped during execution.", step.index)
                    return task

                step.attempts = attempt
                if target_platform == "backend":
                    if step.action_name == "memory.read":
                        query = str(params.get("query") or "")
                        items = await search_memories(db, query=query or None, limit=5)
                        dispatch_result = {
                            "executed": True,
                            "verified": True,
                            "evidence": {
                                "count": len(items),
                                "items": [{"id": m.id, "key": m.key, "content": m.content} for m in items],
                            },
                        }
                    elif step.action_name == "memory.write":
                        mem = await create_memory(
                            db,
                            scope=str(params.get("scope") or "global"),
                            category=str(params.get("category") or "fact"),
                            key=str(params.get("key") or "note"),
                            content=str(params.get("content") or ""),
                            source_device_id=source_device_id,
                        )
                        dispatch_result = {
                            "executed": True,
                            "verified": True,
                            "evidence": {"memory_id": mem.id, "key": mem.key},
                        }
                    elif step.action_name == "system.telemetry.read":
                        win_id = await self._resolve_windows_device(db, target_device_id)
                        if win_id:
                            dispatch_result = await ws_manager.dispatch_and_verify(
                                win_id,
                                step.action_name,
                                params,
                                timeout_seconds=15.0,
                            )
                        else:
                            dispatch_result = {
                                "executed": False,
                                "verified": False,
                                "message": "No connected device available to read system telemetry.",
                            }
                    else:
                        dispatch_result = {
                            "executed": False,
                            "verified": False,
                            "message": f"Unsupported backend step action '{step.action_name}'.",
                        }
                else:
                    dispatch_result = await ws_manager.dispatch_and_verify(
                        target_device_id,
                        step.action_name,
                        params,
                        timeout_seconds=15.0,
                    )

                verification = self.verifier.verify(step, dispatch_result)
                if verification.ok:
                    step.status = "completed"
                    step.result = dispatch_result
                    step.completed_at = _iso_now()
                    if step.action_name == "desktop.browser.search":
                        query = str(params.get("query") or "")
                        task.context["last_search_summary"] = _format_search_summary(
                            query, verification.evidence
                        )
                    elif step.action_name == "desktop.youtube.search":
                        task.context["last_youtube_video_id"] = verification.evidence.get("top_video_id") or ""
                        task.context["last_youtube_video_title"] = verification.evidence.get("top_video_title") or ""
                    task.add_log("info", f"Verified step {step.index + 1}: {step.title}", step.index)
                    await record_audit_event(
                        db,
                        event_type="agent.step.executed",
                        actor_device_id=source_device_id,
                        target_device_id=target_device_id,
                        action_name=step.action_name,
                        risk_level=policy.risk_level.value,
                        outcome="executed",
                        details={
                            "task_id": task.task_id,
                            "step_index": step.index,
                            "attempts": step.attempts,
                            "evidence": verification.evidence,
                        },
                    )
                    break

                if verification.retryable and attempt < max_attempts:
                    task.add_log(
                        "warning",
                        f"Step {step.index + 1} encountered transient error ({verification.reason}); retrying once.",
                        step.index,
                    )
                    continue

                step.status = "failed"
                step.error = verification.reason
                step.result = dispatch_result
                step.completed_at = _iso_now()
                task.status = "failed"
                task.error = verification.reason
                task.completed_at = _iso_now()
                task.add_log("error", f"Step {step.index + 1} failed: {verification.reason}", step.index)
                await record_audit_event(
                    db,
                    event_type="agent.step.failed",
                    actor_device_id=source_device_id,
                    target_device_id=target_device_id,
                    action_name=step.action_name,
                    risk_level=policy.risk_level.value,
                    outcome="failed",
                    details={
                        "task_id": task.task_id,
                        "step_index": step.index,
                        "attempts": step.attempts,
                        "reason": verification.reason,
                    },
                )
                return task

        task.status = "completed"
        task.completed_at = _iso_now()
        task.add_log("info", "All autonomous agent steps completed and verified.")
        return task


agent_engine = AgentEngine()
