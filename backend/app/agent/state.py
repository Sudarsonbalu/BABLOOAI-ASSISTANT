"""Task state management and duplicate command prevention for BABLOO Agent."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.db.models.entities import new_id, utc_now


def _iso_now() -> str:
    return utc_now().isoformat()


def normalize_goal(goal: str) -> str:
    """Normalize a goal string for idempotency fingerprinting."""
    cleaned = re.sub(r"\s+", " ", (goal or "").strip().lower())
    return cleaned


def compute_goal_fingerprint(goal: str, target_device_id: str | None) -> str:
    """Compute a deterministic fingerprint for duplicate command detection."""
    payload = f"{normalize_goal(goal)}::{target_device_id or 'auto'}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:20]


@dataclass
class AgentStep:
    """Single executable step within an autonomous agent task."""

    step_id: str
    index: int
    title: str
    action_name: str
    parameters: dict[str, Any] = field(default_factory=dict)
    depends_on: list[int] = field(default_factory=list)
    idempotent: bool = True
    status: str = "pending"
    attempts: int = 0
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    confirmation_id: str | None = None
    started_at: str | None = None
    completed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "index": self.index,
            "title": self.title,
            "action_name": self.action_name,
            "parameters": dict(self.parameters),
            "depends_on": list(self.depends_on),
            "idempotent": self.idempotent,
            "status": self.status,
            "attempts": self.attempts,
            "result": dict(self.result),
            "error": self.error,
            "confirmation_id": self.confirmation_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }


@dataclass
class AgentTask:
    """Tracked autonomous task with ordered steps, logs, and cancellation state."""

    task_id: str
    goal: str
    normalized_goal: str
    fingerprint: str
    language: str = "en-IN"
    target_device_id: str | None = None
    status: str = "pending"
    steps: list[AgentStep] = field(default_factory=list)
    logs: list[dict[str, Any]] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)
    cancel_requested: bool = False
    created_at: str = field(default_factory=_iso_now)
    updated_at: str = field(default_factory=_iso_now)
    completed_at: str | None = None
    error: str | None = None

    def add_log(self, level: str, message: str, step_index: int | None = None) -> None:
        now = _iso_now()
        self.updated_at = now
        self.logs.append(
            {
                "timestamp": now,
                "level": level,
                "message": message,
                "step_index": step_index,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "goal": self.goal,
            "language": self.language,
            "target_device_id": self.target_device_id,
            "status": self.status,
            "cancel_requested": self.cancel_requested,
            "steps": [step.to_dict() for step in self.steps],
            "logs": list(self.logs),
            "error": self.error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
        }


class TaskStateManager:
    """In-memory task registry with duplicate-command prevention and stop support."""

    def __init__(self, dedup_window_seconds: float = 5.0) -> None:
        self._tasks: dict[str, AgentTask] = {}
        self._dedup_window_seconds = dedup_window_seconds

    def find_duplicate(self, fingerprint: str) -> AgentTask | None:
        """Return an active or very recently completed task with the same fingerprint."""
        now = datetime.now(timezone.utc)
        for task in reversed(list(self._tasks.values())):
            if task.fingerprint != fingerprint:
                continue
            if task.status in {"pending", "running", "awaiting_confirmation"}:
                return task
            if task.status == "completed" and task.completed_at:
                try:
                    completed_dt = datetime.fromisoformat(task.completed_at)
                    if (now - completed_dt).total_seconds() <= self._dedup_window_seconds:
                        return task
                except ValueError:
                    continue
        return None

    def create_task(
        self,
        goal: str,
        language: str,
        target_device_id: str | None,
        steps: list[AgentStep],
        *,
        allow_duplicate: bool = False,
    ) -> tuple[AgentTask, bool]:
        """Create a new AgentTask or return an existing duplicate if prevented."""
        normalized = normalize_goal(goal)
        fingerprint = compute_goal_fingerprint(goal, target_device_id)

        if not allow_duplicate:
            existing = self.find_duplicate(fingerprint)
            if existing is not None:
                existing.add_log(
                    "info",
                    "Duplicate command prevented; returning existing task state.",
                )
                return existing, True

        task = AgentTask(
            task_id=new_id("task"),
            goal=goal.strip(),
            normalized_goal=normalized,
            fingerprint=fingerprint,
            language=language,
            target_device_id=target_device_id,
            status="pending",
            steps=steps,
        )
        task.add_log("info", f"Task planned with {len(steps)} step(s).")
        self._tasks[task.task_id] = task
        return task, False

    def get_task(self, task_id: str) -> AgentTask | None:
        return self._tasks.get(task_id)

    def list_tasks(self, limit: int = 25) -> list[AgentTask]:
        tasks = list(self._tasks.values())
        tasks.reverse()
        return tasks[:limit]

    def cancel_task(self, task_id: str) -> AgentTask | None:
        task = self._tasks.get(task_id)
        if task is None:
            return None
        task.cancel_requested = True
        if task.status in {"pending", "running", "awaiting_confirmation"}:
            task.status = "stopped"
            task.completed_at = _iso_now()
            for step in task.steps:
                if step.status in {"pending", "running", "awaiting_confirmation"}:
                    step.status = "cancelled"
                    step.completed_at = _iso_now()
            task.add_log("warning", "Task stopped by user request.")
        return task

    def clear(self) -> None:
        self._tasks.clear()


task_state_manager = TaskStateManager()
