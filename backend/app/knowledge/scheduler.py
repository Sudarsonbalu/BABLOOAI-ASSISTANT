"""Autonomous background knowledge learning scheduler with load guard, budget, and backoff."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.config import get_settings
from app.core.providers import LLMRouter, get_llm_router
from app.db.models.entities import KnowledgeTask, utc_now
from app.db.session import get_session_factory
from app.knowledge.acquisition import get_budget_status
from app.knowledge.service import learn_topic

logger = logging.getLogger("babloo.knowledge.scheduler")


def _system_under_heavy_load() -> bool:
    """Check whether CPU load is high (pauses background learning gracefully)."""
    try:
        if hasattr(os, "getloadavg"):
            load1, _, _ = os.getloadavg()
            cores = os.cpu_count() or 4
            return load1 > cores * 0.85
    except Exception:
        pass
    return False


class KnowledgeScheduler:
    """Persistent, pausable, budget-aware background knowledge acquisition loop."""

    def __init__(self, router: LLMRouter | None = None) -> None:
        self.router = router or get_llm_router()
        self.state: str = "stopped"  # running | paused | stopped
        self.schedule_mode: str = "daily"  # manual | daily | weekly | topic
        self.current_topic: str | None = None
        self.last_run_at: str | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None

    def status(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "schedule_mode": self.schedule_mode,
            "current_topic": self.current_topic,
            "last_run_at": self.last_run_at,
            "budget": get_budget_status(),
            "system_under_load": _system_under_heavy_load(),
        }

    def start(self) -> dict[str, Any]:
        if not get_settings().knowledge_scheduler_enabled:
            self.state = "paused"
            return self.status()
        if self._task is None or self._task.done():
            self._stop_event = asyncio.Event()
            self.state = "running"
            self._task = asyncio.create_task(self._loop(), name="babloo_knowledge_scheduler")
        else:
            self.state = "running"
        logger.info("knowledge.scheduler.started mode=%s", self.schedule_mode)
        return self.status()

    def pause(self) -> dict[str, Any]:
        self.state = "paused"
        logger.info("knowledge.scheduler.paused")
        return self.status()

    def resume(self) -> dict[str, Any]:
        if self._task is None or self._task.done():
            return self.start()
        self.state = "running"
        logger.info("knowledge.scheduler.resumed")
        return self.status()

    async def stop(self) -> dict[str, Any]:
        self.state = "stopped"
        if self._stop_event is not None:
            self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        logger.info("knowledge.scheduler.stopped")
        return self.status()

    async def enqueue_task(
        self,
        *,
        topic: str,
        task_type: str = "learn",
        schedule_mode: str = "manual",
    ) -> KnowledgeTask:
        factory = get_session_factory()
        async with factory() as db:
            task = KnowledgeTask(
                topic=topic.strip()[:200],
                task_type=task_type,
                schedule_mode=schedule_mode,
                status="pending",
                next_run_at=utc_now(),
            )
            db.add(task)
            await db.commit()
            await db.refresh(task)
            return task

    async def run_pending_once(self) -> dict[str, Any]:
        """Execute up to one pending knowledge task safely with exponential backoff on failure."""
        if self.state == "paused" or _system_under_heavy_load():
            return {"executed": False, "reason": "paused_or_high_load"}
        budget = get_budget_status()
        if budget["remaining"] <= 0:
            return {"executed": False, "reason": "daily_budget_exhausted"}

        factory = get_session_factory()
        now = utc_now()
        async with factory() as db:
            stmt = (
                select(KnowledgeTask)
                .where(
                    KnowledgeTask.status == "pending",
                    (KnowledgeTask.next_run_at.is_(None) | (KnowledgeTask.next_run_at <= now)),
                )
                .order_by(KnowledgeTask.created_at.asc())
                .limit(1)
            )
            task = (await db.execute(stmt)).scalar_one_or_none()
            if task is None:
                return {"executed": False, "reason": "no_pending_tasks"}
            if task.next_run_at:
                nra = (
                    task.next_run_at.replace(tzinfo=timezone.utc)
                    if task.next_run_at.tzinfo is None
                    else task.next_run_at
                )
                if nra > now:
                    return {"executed": False, "reason": "scheduled_later"}

            task.status = "running"
            task.attempts += 1
            self.current_topic = task.topic
            await db.commit()

            try:
                res = await learn_topic(
                    db,
                    topic=task.topic,
                    router=self.router,
                    actor_device_id="knowledge_scheduler",
                    force_update=(task.task_type == "update"),
                )
                task.status = "completed"
                task.last_error = None
                task.result_summary = (
                    f"Stored {res['stored_count']} items, {res['updated']} updated, "
                    f"{res['duplicates']} duplicates ({res['reliability']})."
                )
                self.last_run_at = utc_now().isoformat()
                if self.schedule_mode in ("daily", "weekly"):
                    delta = timedelta(days=1 if self.schedule_mode == "daily" else 7)
                    db.add(
                        KnowledgeTask(
                            topic=task.topic,
                            task_type="update",
                            status="pending",
                            next_run_at=utc_now() + delta,
                        )
                    )
                await db.commit()
                return {"executed": True, "task_id": task.id, "result": res}
            except Exception as exc:
                backoff_sec = min(3600, 30 * (2 ** min(task.attempts, 6)))
                task.last_error = str(exc)[:400]
                if task.attempts >= 3:
                    task.status = "failed"
                else:
                    task.status = "pending"
                    task.next_run_at = utc_now() + timedelta(seconds=backoff_sec)
                await db.commit()
                logger.warning("knowledge.scheduler.task_error task_id=%s err=%s", task.id, exc)
                return {"executed": False, "task_id": task.id, "error": task.last_error}
            finally:
                self.current_topic = None

    async def _loop(self) -> None:
        stop_ev = self._stop_event or asyncio.Event()
        while not stop_ev.is_set():
            try:
                if self.state == "running":
                    await self.run_pending_once()
                await asyncio.wait_for(stop_ev.wait(), timeout=20.0)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning("knowledge.scheduler.loop_error err=%s", exc)
                await asyncio.sleep(5.0)


knowledge_scheduler = KnowledgeScheduler()
