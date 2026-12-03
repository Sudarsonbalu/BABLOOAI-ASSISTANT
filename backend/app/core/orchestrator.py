"""BABLOO Core Orchestrator: Understand -> Plan -> Permission Check -> Confirm -> Execute -> Verify."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.desktop_catalog import validate_desktop_target
from app.core.intent import CommandPlan, plan_command
from app.core.persona import build_multilingual_system_prompt
from app.core.providers import LLMRouter, get_llm_router
from app.core.tamil_nlp import format_tamil_reply
from app.db.models.entities import Device, new_id
from app.memory.store import (
    add_conversation_turn,
    create_memory,
    get_recent_turns,
    search_memories,
)
from app.security.audit import record_audit_event
from app.security.autonomy import evaluate_autonomy_gate
from app.security.confirmation import create_confirmation
from app.security.permissions import check_permission
from app.ws.manager import ws_manager

DeviceDispatcher = Callable[[str, str, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class OrchestrationResult:
    """Explicitly separates AI-generated text from real verified device actions."""

    command_id: str
    status: str  # completed | awaiting_confirmation | denied | failed
    response_type: str  # ai_generated | verified_action | confirmation_required | security_denied
    action_executed: bool
    verified: bool
    requires_confirmation: bool
    confirmation_id: str | None
    reply_text: str
    language: str
    provider: str | None = None
    model: str | None = None
    plan: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)


class BablooOrchestrator:
    """Executes the security-first BABLOO command lifecycle."""

    def __init__(self, router: LLMRouter | None = None) -> None:
        self.router = router or get_llm_router()
        self._session_languages: dict[str, str] = {}
        self._idempotency_cache: dict[str, tuple[float, OrchestrationResult]] = {}

    def get_session_language(self, session_id: str, requested: str = "auto") -> str:
        if requested != "auto":
            return requested
        return self._session_languages.get(session_id, "auto")

    def resolve_effective_language(
        self,
        *,
        session_id: str,
        requested: str,
        detected: str,
        intent_type: str,
    ) -> str:
        """
        Centralized language-resolution policy shared by Chat Mode and Voice Mode.
        Priority:
        1. Explicit language switch in current message
        2. Explicit non-auto language requested for this turn
        3. Language detected from the current user message (never overridden by old turns)
        4. Session preference only for short OS/tool commands after an explicit switch
        """
        if requested != "auto":
            return requested
        if detected != "en" or intent_type == "conversation":
            return detected
        session_lang = self._session_languages.get(session_id, "auto")
        return session_lang if session_lang != "auto" else detected

    def detect_and_resolve_language(
        self,
        *,
        text: str,
        session_id: str = "default",
        preferred_language: str = "auto",
    ) -> dict[str, Any]:
        """Single centralized language detection + resolution entry point for Chat & Voice."""
        from app.core.tamil_nlp import detect_language_mode

        detected, has_tamil, has_tanglish = detect_language_mode(text)
        planned = plan_command(text)
        effective = self.resolve_effective_language(
            session_id=session_id,
            requested=preferred_language,
            detected=detected,
            intent_type=planned.intent_type,
        )
        confidence = 0.98 if (has_tamil or detected in ("ml", "te", "kn", "hi")) else (0.9 if has_tanglish else 0.88)
        return {
            "detected_language": detected,
            "effective_language": effective,
            "confidence": confidence,
            "has_tamil_script": has_tamil,
            "has_tanglish": has_tanglish,
        }

    async def handle_command(
        self,
        db: AsyncSession,
        *,
        text: str,
        source_device: Device,
        session_id: str = "default",
        target_device_id: str | None = None,
        preferred_provider: str = "auto",
        preferred_language: str = "auto",
        dispatcher: DeviceDispatcher | None = None,
        request_id: str | None = None,
    ) -> OrchestrationResult:
        """Run Understand -> Plan -> Permission Check -> Confirm -> Execute -> Verify."""
        cache_key: str | None = None
        if request_id:
            import time

            cache_key = f"{source_device.id}::{session_id}::{text.strip()}::{request_id}"
            now_ts = time.monotonic()
            cached = self._idempotency_cache.get(cache_key)
            if cached and (now_ts - cached[0]) < 120.0:
                return cached[1]
        result = await self._handle_command_impl(
            db,
            text=text,
            source_device=source_device,
            session_id=session_id,
            target_device_id=target_device_id,
            preferred_provider=preferred_provider,
            preferred_language=preferred_language,
            dispatcher=dispatcher,
        )
        if cache_key:
            import time

            if len(self._idempotency_cache) > 100:
                self._idempotency_cache.clear()
            self._idempotency_cache[cache_key] = (time.monotonic(), result)
        return result

    async def _handle_command_impl(
        self,
        db: AsyncSession,
        *,
        text: str,
        source_device: Device,
        session_id: str = "default",
        target_device_id: str | None = None,
        preferred_provider: str = "auto",
        preferred_language: str = "auto",
        dispatcher: DeviceDispatcher | None = None,
    ) -> OrchestrationResult:
        command_id = new_id("cmd")

        # 1. Understand & Plan
        explicit_target = await self._resolve_target_device(db, source_device, target_device_id)
        plan: CommandPlan = plan_command(
            text,
            default_target_platform=explicit_target.platform if explicit_target else "windows",
        )
        effective_lang = self.resolve_effective_language(
            session_id=session_id,
            requested=preferred_language,
            detected=plan.language,
            intent_type=plan.intent_type,
        )
        target_device = await self._resolve_target_device_for_plan(
            db, source_device, target_device_id, plan.target_platform
        )

        await add_conversation_turn(
            db,
            session_id=session_id,
            device_id=source_device.id,
            role="user",
            content=text,
            language=effective_lang,
        )

        # 1.5. Language switch command
        if plan.intent_type == "language_switch":
            target_lang = str(plan.parameters.get("target_language", "auto"))
            self._session_languages[session_id] = target_lang
            reply = format_tamil_reply("lang_switched", target_lang, target=target_lang)
            await add_conversation_turn(
                db,
                session_id=session_id,
                device_id=source_device.id,
                role="assistant",
                content=reply,
                language=target_lang,
            )
            await db.commit()
            return OrchestrationResult(
                command_id=command_id,
                status="completed",
                response_type="ai_generated",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=reply,
                language=target_lang,
                plan={"intent_type": "language_switch", "target_language": target_lang},
            )

        # 1.75. Autonomous Knowledge Learning / Updating
        if plan.intent_type in ("knowledge_learn", "knowledge_update"):
            from app.knowledge.service import learn_topic

            topic = str(plan.parameters.get("topic", text)).strip()
            res = await learn_topic(
                db,
                topic=topic,
                router=self.router,
                actor_device_id=source_device.id,
                force_update=(plan.intent_type == "knowledge_update"),
            )
            items = res.get("items", [])
            if items:
                summaries = " ".join(it["summary"] for it in items[:2])
                cites = " ".join(f"[{it['publisher']}]({it['source_url']})" for it in items[:3])
                reply = (
                    f"Learned about '{topic}' ({res['stored_count']} new, {res['updated']} updated, "
                    f"status: {res['reliability']}). {summaries}\nSources: {cites}"
                )
            else:
                reply = res.get("message") or f"Checked '{topic}' ({res['duplicates']} already known)."
            return OrchestrationResult(
                command_id=command_id,
                status="completed",
                response_type="ai_generated",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=reply,
                language=effective_lang,
                provider="knowledge_engine",
                model=res.get("reliability"),
                plan={"intent_type": plan.intent_type, "topic": topic},
                evidence={"knowledge_result": res},
            )

        # 1.8. Live Information path (Weather, Air Quality, Currency, World Time, News)
        if plan.intent_type == "live_info":
            from app.core.live_info import get_live_info_registry

            reg = get_live_info_registry()
            if plan.action_name == "live.weather":
                live_res = await reg.get_weather(
                    str(plan.parameters.get("location", "")),
                    include_tomorrow=bool(plan.parameters.get("include_tomorrow", False)),
                )
            elif plan.action_name == "live.currency":
                live_res = await reg.convert_currency(
                    float(plan.parameters.get("amount", 1.0)),
                    str(plan.parameters.get("from", "USD")),
                    str(plan.parameters.get("to", "INR")),
                )
            elif plan.action_name == "live.time":
                live_res = await reg.get_world_time(str(plan.parameters.get("location", "Asia/Kolkata")))
            elif plan.action_name == "live.news":
                live_res = await reg.search_web_or_news(str(plan.parameters.get("query", text)), news_mode=True)
            else:
                live_res = await reg.search_web_or_news(text, news_mode=False)

            reply = (
                f"{live_res.summary}\n(Source: {live_res.source} @ {live_res.timestamp})"
                if live_res.success
                else f"{live_res.error or 'Live lookup failed.'} (Source: {live_res.source})"
            )
            await add_conversation_turn(
                db,
                session_id=session_id,
                device_id=source_device.id,
                role="assistant",
                content=reply,
                language=effective_lang,
                meta={"response_type": "live_info", "source": live_res.source},
            )
            return OrchestrationResult(
                command_id=command_id,
                status="completed" if live_res.success else "failed",
                response_type="live_info" if live_res.success else "action_failed",
                action_executed=live_res.success,
                verified=live_res.verified,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=reply,
                language=effective_lang,
                provider=live_res.source,
                model="live_registry",
                plan={"intent_type": "live_info", "action_name": plan.action_name},
                evidence={
                    "success": live_res.success,
                    "data": live_res.data,
                    "error": live_res.error,
                    "source": live_res.source,
                    "timestamp": live_res.timestamp,
                    "verified": live_res.verified,
                },
            )

        # 1.9. Universal Autonomous Agent path for compound or planner-handled action commands
        if plan.intent_type == "conversation" and plan.action_name is None:
            from app.agent.engine import AgentEngine
            from app.agent.planner import classify_intent, plan_agent_task_with_gemini
            from app.agent.state import task_state_manager

            if classify_intent(text) != "general.conversation":
                _, agent_steps = await plan_agent_task_with_gemini(text)
                if agent_steps:
                    task, _ = task_state_manager.create_task(
                        text,
                        effective_lang,
                        target_device_id,
                        agent_steps,
                        allow_duplicate=True,
                    )
                    engine = AgentEngine()
                    await engine.execute_task(
                        db,
                        task,
                        source_device_id=source_device.id,
                        granted_scopes=source_device.granted_scopes or None,
                    )
                    await db.commit()
                    completed_steps = [s for s in task.steps if s.status == "completed"]
                    awaiting_step = next((s for s in task.steps if s.status == "awaiting_confirmation"), None)
                    failed_step = next((s for s in task.steps if s.status == "failed"), None)
                    all_verified = bool(completed_steps) and task.status == "completed" and all(
                        bool(s.result.get("verified")) for s in completed_steps
                    )

                    if awaiting_step is not None:
                        reply = (
                            f"Approval required for step '{awaiting_step.title}' "
                            f"({awaiting_step.action_name}). Confirm in Security / Agent Workspace."
                        )
                        resp_status = "awaiting_confirmation"
                        resp_type = "confirmation_required"
                    elif task.status == "completed":
                        step_msgs = [str(s.result.get("message") or s.title) for s in completed_steps]
                        reply = " ".join(m for m in step_msgs if m) or f"Completed {len(completed_steps)} step(s)."
                        resp_status = "completed"
                        resp_type = "action_verified"
                    else:
                        err_msg = (failed_step.error if failed_step else None) or task.error or "Task failed."
                        partial = (
                            f"Completed {len(completed_steps)}/{len(task.steps)} step(s). "
                            if completed_steps
                            else ""
                        )
                        reply = f"{partial}{err_msg}"
                        resp_status = "failed"
                        resp_type = "action_failed"

                    await add_conversation_turn(
                        db,
                        session_id=session_id,
                        device_id=source_device.id,
                        role="assistant",
                        content=reply,
                        language=effective_lang,
                        meta={"response_type": resp_type, "task_id": task.task_id},
                    )
                    return OrchestrationResult(
                        command_id=command_id,
                        status=resp_status,
                        response_type=resp_type,
                        action_executed=bool(completed_steps),
                        verified=all_verified,
                        requires_confirmation=awaiting_step is not None,
                        confirmation_id=awaiting_step.confirmation_id if awaiting_step else None,
                        reply_text=reply,
                        language=effective_lang,
                        provider="babloo_agent_engine",
                        model="autonomous_planner",
                        plan={
                            "intent_type": "autonomous_agent_task",
                            "task_id": task.task_id,
                            "steps": [s.to_dict() for s in task.steps],
                        },
                        evidence={
                            "task_id": task.task_id,
                            "task_status": task.status,
                            "step_results": [
                                {
                                    "index": s.index,
                                    "action": s.action_name,
                                    "status": s.status,
                                    "verified": bool(s.result.get("verified")),
                                    "message": s.result.get("message"),
                                    "evidence": s.result.get("evidence"),
                                }
                                for s in task.steps
                            ],
                        },
                    )

        # 2. Conversational path (no OS action)
        if plan.intent_type == "conversation" or plan.action_name is None:
            if plan.conversational_intent in (
                "greeting",
                "status_chat",
                "help_query",
                "tamil_capability_query",
                "wellbeing_query",
            ):
                reply_lang = (
                    "ta"
                    if (plan.conversational_intent == "tamil_capability_query" and effective_lang != "tanglish")
                    else effective_lang
                )
                reply = format_tamil_reply(plan.conversational_intent, reply_lang)
                effective_lang = reply_lang
                provider_name, model_name = "babloo_tamil_nlp", "persona"
            else:
                reply, provider_name, model_name = await self._generate_ai_reply(
                    db,
                    text=text,
                    session_id=session_id,
                    preferred_provider=preferred_provider,
                    response_language=effective_lang,
                    source_device_id=source_device.id,
                )
            await add_conversation_turn(
                db,
                session_id=session_id,
                device_id=source_device.id,
                role="assistant",
                content=reply,
                language=effective_lang,
                meta={"response_type": "ai_generated", "provider": provider_name},
            )
            return OrchestrationResult(
                command_id=command_id,
                status="completed",
                response_type="ai_generated",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=reply,
                language=effective_lang,
                provider=provider_name,
                model=model_name,
                plan={"intent_type": plan.intent_type, "rationale": plan.rationale},
            )

        # 3. Permission Check
        target_platform = plan.target_platform
        allowed, reason, policy = check_permission(
            source_device.granted_scopes,
            plan.action_name,
            target_platform,
        )
        if not allowed or policy is None:
            await record_audit_event(
                db,
                event_type="command.denied",
                actor_device_id=source_device.id,
                target_device_id=target_device.id if target_device else None,
                action_name=plan.action_name,
                risk_level=policy.risk_level.value if policy else "unknown",
                outcome="denied",
                details={"reason": reason, "command_id": command_id},
            )
            await db.commit()
            return OrchestrationResult(
                command_id=command_id,
                status="denied",
                response_type="security_denied",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=f"Permission denied: {reason}",
                language=effective_lang,
                plan={"intent_type": plan.intent_type, "action_name": plan.action_name},
            )

        # 3.5. Validate allowlisted Windows targets before confirmation/execution
        if plan.action_name == "desktop.app.launch":
            raw_app = str(plan.parameters.get("app_name", ""))
            spec = validate_desktop_target(raw_app)
            if spec is None:
                await record_audit_event(
                    db,
                    event_type="command.denied",
                    actor_device_id=source_device.id,
                    target_device_id=target_device.id if target_device else None,
                    action_name=plan.action_name,
                    risk_level=policy.risk_level.value,
                    outcome="denied",
                    details={"reason": f"Unapproved application '{raw_app}'", "command_id": command_id},
                )
                await db.commit()
                return OrchestrationResult(
                    command_id=command_id,
                    status="denied",
                    response_type="security_denied",
                    action_executed=False,
                    verified=False,
                    requires_confirmation=False,
                    confirmation_id=None,
                    reply_text=f"Application '{raw_app}' is not in the approved Windows allowlist.",
                    language=effective_lang,
                    plan={"intent_type": plan.intent_type, "action_name": plan.action_name},
                )
            plan.parameters = {
                "app_name": spec.canonical_name,
                "display_name": spec.display_name,
                "kind": spec.kind,
                "target": spec.target,
            }

        # 4. Autonomy & Confirmation Gate
        resolved_target_id = target_device.id if target_device else source_device.id
        allowed_autonomy, needs_confirm, autonomy_reason = evaluate_autonomy_gate(
            policy, plan.parameters
        )
        if not allowed_autonomy:
            await record_audit_event(
                db,
                event_type="command.emergency_halted",
                actor_device_id=source_device.id,
                target_device_id=resolved_target_id,
                action_name=plan.action_name,
                risk_level=policy.risk_level.value,
                outcome="denied",
                details={"reason": autonomy_reason, "command_id": command_id},
            )
            await db.commit()
            return OrchestrationResult(
                command_id=command_id,
                status="denied",
                response_type="security_denied",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=autonomy_reason,
                language=effective_lang,
                plan={"intent_type": plan.intent_type, "action_name": plan.action_name},
            )

        if needs_confirm:
            confirmation = await create_confirmation(
                db,
                command_id=command_id,
                source_device_id=source_device.id,
                target_device_id=resolved_target_id,
                action_name=plan.action_name,
                parameters=plan.parameters,
                risk_level=policy.risk_level.value,
            )
            if plan.action_name == "desktop.app.launch":
                display = plan.parameters.get("display_name", plan.parameters.get("app_name", "application"))
                msg = format_tamil_reply("confirm_app_launch", effective_lang, display=str(display))
            else:
                msg = (
                    f"Confirmation required ({policy.risk_level.value} risk) before executing "
                    f"'{plan.action_name}'. Approve confirmation '{confirmation.id}' to proceed."
                )
            return OrchestrationResult(
                command_id=command_id,
                status="awaiting_confirmation",
                response_type="confirmation_required",
                action_executed=False,
                verified=False,
                requires_confirmation=True,
                confirmation_id=confirmation.id,
                reply_text=msg,
                language=effective_lang,
                plan={
                    "intent_type": plan.intent_type,
                    "action_name": plan.action_name,
                    "risk_level": policy.risk_level.value,
                    "parameters": plan.parameters,
                },
            )

        # 5. Execute & 6. Verify (Backend memory actions or dispatched device actions)
        return await self.execute_verified_action(
            db,
            command_id=command_id,
            source_device_id=source_device.id,
            target_device_id=resolved_target_id,
            action_name=plan.action_name,
            parameters=plan.parameters,
            language=effective_lang,
            risk_level=policy.risk_level.value,
            dispatcher=dispatcher,
        )

    async def execute_verified_action(
        self,
        db: AsyncSession,
        *,
        command_id: str,
        source_device_id: str,
        target_device_id: str,
        action_name: str,
        parameters: dict[str, Any],
        language: str = "en",
        risk_level: str = "low",
        dispatcher: DeviceDispatcher | None = None,
    ) -> OrchestrationResult:
        """Execute an authorized action and require explicit verification before claiming success."""
        if action_name == "memory.write":
            item = await create_memory(
                db,
                key=parameters.get("key", "note"),
                content=parameters.get("content", ""),
                source_device_id=source_device_id,
            )
            await record_audit_event(
                db,
                event_type="action.executed",
                actor_device_id=source_device_id,
                target_device_id="backend",
                action_name=action_name,
                risk_level=risk_level,
                outcome="verified",
                details={"memory_id": item.id},
            )
            await db.commit()
            return OrchestrationResult(
                command_id=command_id,
                status="completed",
                response_type="verified_action",
                action_executed=True,
                verified=True,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=f"Verified: stored memory '{item.id}'.",
                language=language,
                evidence={"memory_id": item.id},
            )

        if action_name == "memory.read":
            items = await search_memories(db, query=parameters.get("query"))
            return OrchestrationResult(
                command_id=command_id,
                status="completed",
                response_type="verified_action",
                action_executed=True,
                verified=True,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=f"Verified: found {len(items)} matching memory entries.",
                language=language,
                evidence={"count": len(items), "memory_ids": [m.id for m in items]},
            )

        # Device action requires an active dispatcher (WebSocket node)
        if dispatcher is None:
            await record_audit_event(
                db,
                event_type="action.failed",
                actor_device_id=source_device_id,
                target_device_id=target_device_id,
                action_name=action_name,
                risk_level=risk_level,
                outcome="failed",
                details={"reason": "Target device is not connected via WebSocket."},
            )
            await db.commit()
            return OrchestrationResult(
                command_id=command_id,
                status="failed",
                response_type="verified_action",
                action_executed=False,
                verified=False,
                requires_confirmation=False,
                confirmation_id=None,
                reply_text=(
                    f"Cannot verify '{action_name}': target device '{target_device_id}' "
                    "is not currently connected."
                ),
                language=language,
            )

        result = await dispatcher(target_device_id, action_name, parameters)
        verified = bool(result.get("verified", False))
        executed = bool(result.get("executed", verified))
        outcome = "verified" if verified else "failed"
        await record_audit_event(
            db,
            event_type="action.executed",
            actor_device_id=source_device_id,
            target_device_id=target_device_id,
            action_name=action_name,
            risk_level=risk_level,
            outcome=outcome,
            details=result,
        )
        await db.commit()

        return OrchestrationResult(
            command_id=command_id,
            status="completed" if verified else "failed",
            response_type="verified_action",
            action_executed=executed,
            verified=verified,
            requires_confirmation=False,
            confirmation_id=None,
            reply_text=result.get("message", f"Action '{action_name}' outcome: {outcome}."),
            language=language,
            evidence=result,
        )

    async def _resolve_target_device(
        self,
        db: AsyncSession,
        source_device: Device,
        target_device_id: str | None,
    ) -> Device | None:
        if not target_device_id:
            return source_device
        stmt = select(Device).where(Device.id == target_device_id, Device.is_active.is_(True))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def _resolve_target_device_for_plan(
        self,
        db: AsyncSession,
        source_device: Device,
        target_device_id: str | None,
        target_platform: str,
    ) -> Device | None:
        # Windows actions must always target a live Windows desktop agent.
        if target_platform == "windows":
            if target_device_id:
                preferred = await self._resolve_target_device(
                    db, source_device, target_device_id
                )
                if (
                    preferred
                    and preferred.platform == "windows"
                    and ws_manager.is_connected(preferred.id)
                ):
                    return preferred

            stmt = select(Device).where(
                Device.platform == "windows",
                Device.is_active.is_(True),
            ).order_by(Device.last_seen_at.desc())

            result = await db.execute(stmt)
            candidates = list(result.scalars().all())

            for device in candidates:
                if ws_manager.is_connected(device.id):
                    return device

            # Do not fall back to the browser/source device or an offline agent.
            return None

        if target_device_id:
            return await self._resolve_target_device(
                db, source_device, target_device_id
            )

        if target_platform == "backend" or source_device.platform == target_platform:
            return source_device

        stmt = select(Device).where(
            Device.platform == target_platform,
            Device.is_active.is_(True),
        )
        result = await db.execute(stmt)
        candidates = list(result.scalars().all())

        if not candidates:
            return source_device

        for device in candidates:
            if ws_manager.is_connected(device.id):
                return device

        return candidates[0]

    async def build_ai_messages(
        self,
        db: AsyncSession,
        *,
        text: str,
        session_id: str,
        response_language: str = "auto",
        source_device_id: str | None = None,
    ) -> tuple[list[dict[str, str]], dict[str, Any] | None]:
        """Assemble system prompt, reasoning mode, personal profile, memories, knowledge RAG, and turns."""
        from app.knowledge.personal import get_personal_profile
        from app.knowledge.service import retrieve_knowledge_context
        from app.reasoning.engine import classify_reasoning_mode

        import re

        memories = await search_memories(db, query=text, limit=5)
        is_simple_fact_query = bool(
            re.match(r"^(?:what\s+is|who\s+is|define|explain|can\s+you)\b", text.strip(), re.IGNORECASE)
            and len(text.split()) <= 10
        )
        turns = await get_recent_turns(db, session_id=session_id, limit=2 if is_simple_fact_query else 8)
        if is_simple_fact_query:
            turns = [t for t in turns if (t.meta or {}).get("response_type") != "verified_action"]

        knowledge_ctx: dict[str, Any] | None = None
        try:
            knowledge_ctx = await retrieve_knowledge_context(
                db,
                query=text,
                router=self.router,
                allow_live_fetch=True,
                actor_device_id=source_device_id or "system",
            )
        except Exception:
            knowledge_ctx = None

        sys_prompt = build_multilingual_system_prompt(response_language)
        r_mode = classify_reasoning_mode(text)
        if r_mode != "standard":
            sys_prompt += (
                f"\nREASONING MODE ({r_mode}): Structure your answer clearly with objective, key options/trade-offs "
                "or debugging steps, verified facts vs assumptions, and a clear recommendation without exposing raw internal scratchpads."
            )

        messages: list[dict[str, str]] = [{"role": "system", "content": sys_prompt}]
        if source_device_id:
            profile = await get_personal_profile(db, source_device_id)
            if profile.get("consent_granted"):
                messages.append(
                    {
                        "role": "system",
                        "content": (
                            f"Authorized Personal Profile (user={profile.get('name')}, "
                            f"skills={profile.get('skills')}, goals={profile.get('learning_goals')}):"
                        ),
                    }
                )
        if memories:
            mem_block = "\n".join(f"- [{m.scope}/{m.category}] {m.key}: {m.content}" for m in memories)
            messages.append({"role": "system", "content": f"Relevant user memories:\n{mem_block}"})

        if knowledge_ctx and (
            knowledge_ctx["known_facts"]
            or knowledge_ctx["verified_current"]
            or knowledge_ctx["conflicting"]
        ):
            kb_lines: list[str] = []
            if knowledge_ctx["known_facts"]:
                kb_lines.append("Known Verified Facts: " + " | ".join(knowledge_ctx["known_facts"][:2]))
            if knowledge_ctx["verified_current"]:
                kb_lines.append("Verified Current Info: " + " | ".join(knowledge_ctx["verified_current"][:2]))
            if knowledge_ctx["conflicting"]:
                kb_lines.append("Conflicting Info (note uncertainty): " + " | ".join(knowledge_ctx["conflicting"][:2]))
            messages.append(
                {
                    "role": "system",
                    "content": (
                        "Retrieved BABLOO Knowledge Base Context (distinguish verified facts vs AI inference; "
                        "do not present unverified/conflicting claims as certain):\n" + "\n".join(kb_lines)
                    ),
                }
            )

        for t in turns:
            messages.append({"role": t.role, "content": t.content})
        return messages, knowledge_ctx

    async def _generate_ai_reply(
        self,
        db: AsyncSession,
        *,
        text: str,
        session_id: str,
        preferred_provider: str,
        response_language: str = "auto",
        source_device_id: str | None = None,
    ) -> tuple[str, str, str]:
        from app.reasoning.engine import classify_reasoning_mode, run_reasoning_pipeline

        reasoning_mode = classify_reasoning_mode(text)
        if reasoning_mode != "standard":
            try:
                res = await run_reasoning_pipeline(
                    db,
                    query=text,
                    session_id=session_id,
                    device_id=source_device_id or "system",
                    router=self.router,
                    language=response_language,
                    preferred_provider=preferred_provider,
                    mode=reasoning_mode,
                    allow_live_fetch=True,
                )
                return res["user_reply"], res["provider"], res["model"]
            except Exception:
                pass

        messages, knowledge_ctx = await self.build_ai_messages(
            db,
            text=text,
            session_id=session_id,
            response_language=response_language,
            source_device_id=source_device_id,
        )

        llm_resp = await self.router.generate(messages, preferred=preferred_provider)
        reply_text = llm_resp.text
        if knowledge_ctx and knowledge_ctx.get("citations"):
            cites = " · ".join(
                f"[{c['title']}]({c['url']})" for c in knowledge_ctx["citations"][:2]
            )
            if cites and "http" not in reply_text:
                reply_text = f"{reply_text}\n\nSources: {cites}"
        return reply_text, llm_resp.provider, llm_resp.model
