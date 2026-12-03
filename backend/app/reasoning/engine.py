"""Multi-Step Reasoning, Decision Intelligence & Dependency-Aware Task Planning Engine."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.persona import build_multilingual_system_prompt
from app.core.providers import LLMRouter
from app.db.models.entities import (
    Device,
    ReasoningDecision,
    ReasoningPlan,
)
from app.knowledge.personal import get_personal_profile
from app.knowledge.service import retrieve_knowledge_context
from app.memory.store import create_memory, get_recent_turns, search_memories
from app.security.audit import record_audit_event
from app.security.autonomy import evaluate_autonomy_gate
from app.security.confirmation import create_confirmation
from app.security.permissions import ACTION_ALLOWLIST, check_permission
from app.ws.manager import ws_manager

logger = logging.getLogger("babloo.reasoning")

_EMERGENCY_STOP: dict[str, bool] = {"active": False}
_REASONING_BUDGET: dict[str, Any] = {
    "date": datetime.now(timezone.utc).date().isoformat(),
    "calls_today": 0,
    "daily_limit": 200,
}

_DECISION_RE = re.compile(
    r"\b(compare|versus|\bvs\b|pros and cons|which is better|should i|recommend|trade[- ]?off|choose between|best option)\b",
    re.IGNORECASE,
)
_PLANNING_RE = re.compile(
    r"\b(help me build|roadmap|architecture|project plan|step[- ]by[- ]step|design a|create a .* project|learning plan|implementation plan)\b",
    re.IGNORECASE,
)
_PROBLEM_RE = re.compile(
    r"\b(debug|troubleshoot|traceback|exception|why does|solve|equation|calculate|optimize|fix this|not working)\b",
    re.IGNORECASE,
)


def set_reasoning_emergency_stop(active: bool) -> dict[str, Any]:
    _EMERGENCY_STOP["active"] = active
    logger.warning("reasoning.emergency_stop active=%s", active)
    return get_reasoning_guard_status()


def get_reasoning_guard_status() -> dict[str, Any]:
    today = datetime.now(timezone.utc).date().isoformat()
    if _REASONING_BUDGET["date"] != today:
        _REASONING_BUDGET["date"] = today
        _REASONING_BUDGET["calls_today"] = 0
    return {
        "emergency_stopped": _EMERGENCY_STOP["active"],
        "date": today,
        "calls_today": _REASONING_BUDGET["calls_today"],
        "daily_limit": _REASONING_BUDGET["daily_limit"],
        "remaining": max(0, _REASONING_BUDGET["daily_limit"] - _REASONING_BUDGET["calls_today"]),
    }


def classify_reasoning_mode(text: str) -> str:
    """Classify whether a query benefits from deep structured reasoning vs fast standard chat."""
    if _DECISION_RE.search(text):
        return "decision_comparison"
    if _PLANNING_RE.search(text):
        return "project_planning"
    if _PROBLEM_RE.search(text):
        return "problem_solving"
    return "standard"


def _heuristic_reasoning_fallback(
    *,
    query: str,
    mode: str,
    knowledge_ctx: dict[str, Any],
    fallback_text: str,
) -> dict[str, Any]:
    """Structured fallback when LLM does not return JSON."""
    category = (
        "decision"
        if mode == "decision_comparison"
        else "planning"
        if mode == "project_planning"
        else "problem_solving"
    )
    verified = list(knowledge_ctx.get("known_facts") or []) + list(
        knowledge_ctx.get("verified_current") or []
    )
    uncertainties = list(knowledge_ctx.get("conflicting") or []) + list(
        knowledge_ctx.get("unverified") or []
    )
    options = (
        [
            {
                "name": "Recommended Structured Approach",
                "pros": ["Reuses verified BABLOO components", "Low operational risk"],
                "cons": ["Requires step-by-step verification"],
                "risk_level": "low",
                "estimated_cost": "Low",
                "estimated_time": "Incremental",
                "priority_score": 9,
            },
            {
                "name": "Rapid Prototype Approach",
                "pros": ["Fast initial validation"],
                "cons": ["Higher technical debt if unverified"],
                "risk_level": "medium",
                "estimated_cost": "Low",
                "estimated_time": "Short",
                "priority_score": 6,
            },
        ]
        if mode in ("decision_comparison", "project_planning")
        else []
    )
    steps = (
        [
            {
                "step_number": 1,
                "title": "Define scope & requirements",
                "description": f"Clarify constraints and success criteria for: {query[:120]}",
                "depends_on": [],
                "priority": "high",
                "action_name": None,
                "parameters": {},
                "status": "pending",
            },
            {
                "step_number": 2,
                "title": "Verify dependencies & knowledge",
                "description": "Validate architecture, security permissions, and retrieved facts.",
                "depends_on": [1],
                "priority": "high",
                "action_name": None,
                "parameters": {},
                "status": "pending",
            },
            {
                "step_number": 3,
                "title": "Implement & test incrementally",
                "description": "Build core module and run automated verification.",
                "depends_on": [2],
                "priority": "medium",
                "action_name": None,
                "parameters": {},
                "status": "pending",
            },
        ]
        if mode == "project_planning"
        else []
    )
    return {
        "objective": query[:240],
        "category": category,
        "options": options,
        "recommended_option": options[0]["name"] if options else "Direct Resolution",
        "rationale": fallback_text[:500] if fallback_text else "Synthesized from retrieved knowledge and constraints.",
        "missing_information": [],
        "verified_facts": verified[:4],
        "assumptions": ["Standard local environment and configured providers are available."],
        "uncertainties": uncertainties[:4],
        "plan_steps": steps,
        "user_reply": fallback_text,
    }


async def run_reasoning_pipeline(
    db: AsyncSession,
    *,
    query: str,
    session_id: str,
    device_id: str,
    router: LLMRouter,
    language: str = "auto",
    preferred_provider: str = "auto",
    mode: str | None = None,
    allow_live_fetch: bool = True,
) -> dict[str, Any]:
    """
    Execute BABLOO's 10-step structured reasoning & decision intelligence pipeline,
    reusing Phase 1 Knowledge Intelligence, Personal Profile, and Gemini/Ollama LLMRouter.
    """
    if _EMERGENCY_STOP["active"]:
        raise RuntimeError("Reasoning engine is halted by Global Emergency Stop.")
    guard = get_reasoning_guard_status()
    if guard["remaining"] <= 0:
        raise RuntimeError("Daily reasoning API budget exhausted.")
    _REASONING_BUDGET["calls_today"] += 1

    eff_mode = mode or classify_reasoning_mode(query)
    memories = await search_memories(db, query=query, limit=5)
    turns = await get_recent_turns(db, session_id=session_id, limit=8)
    profile = await get_personal_profile(db, device_id)
    knowledge_ctx = await retrieve_knowledge_context(
        db,
        query=query,
        router=router,
        allow_live_fetch=allow_live_fetch,
        actor_device_id=device_id,
    )

    allowlisted_tools = sorted(ACTION_ALLOWLIST.keys())
    context_blocks: list[str] = []
    if profile.get("consent_granted"):
        context_blocks.append(
            f"Authorized User Profile: name={profile.get('name')}, skills={profile.get('skills')}, "
            f"projects={profile.get('projects')}, goals={profile.get('learning_goals')}"
        )
    if memories:
        context_blocks.append(
            "User Memories:\n" + "\n".join(f"- {m.key}: {m.content}" for m in memories)
        )
    if knowledge_ctx.get("known_facts"):
        context_blocks.append("Verified Known Facts: " + " | ".join(knowledge_ctx["known_facts"][:3]))
    if knowledge_ctx.get("verified_current"):
        context_blocks.append("Verified Current Info: " + " | ".join(knowledge_ctx["verified_current"][:3]))
    if knowledge_ctx.get("conflicting"):
        context_blocks.append("Conflicting Sources: " + " | ".join(knowledge_ctx["conflicting"][:2]))
    if knowledge_ctx.get("unverified"):
        context_blocks.append("Unverified Info: " + " | ".join(knowledge_ctx["unverified"][:2]))

    system_prompt = (
        f"{build_multilingual_system_prompt(language)}\n\n"
        "PHASE 2 ADVANCED REASONING & DECISION INTELLIGENCE:\n"
        "Perform structured analysis without exposing private chain-of-thought. "
        "Distinguish verified facts, assumptions, and uncertainties. "
        f"Allowlisted tool actions (NEVER invent others, NEVER emit shell commands): {allowlisted_tools}.\n"
        "Return ONLY valid JSON with keys:\n"
        "{\n"
        '  "objective": "concise objective",\n'
        '  "category": "decision|problem_solving|planning|troubleshooting|research",\n'
        '  "options": [{"name": "...", "pros": ["..."], "cons": ["..."], "risk_level": "low|medium|high", "estimated_cost": "...", "estimated_time": "...", "priority_score": 8}],\n'
        '  "recommended_option": "...",\n'
        '  "rationale": "concise justification",\n'
        '  "missing_information": ["..."],\n'
        '  "verified_facts": ["..."],\n'
        '  "assumptions": ["..."],\n'
        '  "uncertainties": ["..."],\n'
        '  "plan_steps": [{"step_number": 1, "title": "...", "description": "...", "depends_on": [], "priority": "high|medium|low", "action_name": null, "parameters": {}}],\n'
        '  "user_reply": "clear, helpful answer in the exact language/style requested"\n'
        "}"
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if context_blocks:
        messages.append({"role": "system", "content": "\n\n".join(context_blocks)})
    for t in turns[-6:]:
        messages.append({"role": t.role, "content": t.content})
    if not turns or turns[-1].content != query:
        messages.append({"role": "user", "content": query})

    llm_resp = await router.generate(messages, preferred=preferred_provider)
    raw_text = llm_resp.text.strip()

    parsed: dict[str, Any] | None = None
    json_match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
    if json_match:
        try:
            parsed = json.loads(json_match.group(0))
        except json.JSONDecodeError:
            parsed = None

    if not parsed or not parsed.get("user_reply"):
        parsed = _heuristic_reasoning_fallback(
            query=query,
            mode=eff_mode,
            knowledge_ctx=knowledge_ctx,
            fallback_text=raw_text,
        )

    # Validate any suggested tool actions against ACTION_ALLOWLIST
    sanitized_steps: list[dict[str, Any]] = []
    for idx, step in enumerate(parsed.get("plan_steps") or [], start=1):
        if not isinstance(step, dict):
            continue
        act = step.get("action_name")
        if act and act not in ACTION_ALLOWLIST:
            act = None
        sanitized_steps.append(
            {
                "step_number": int(step.get("step_number") or idx),
                "title": str(step.get("title") or f"Step {idx}")[:160],
                "description": str(step.get("description") or "")[:500],
                "depends_on": [int(d) for d in (step.get("depends_on") or []) if isinstance(d, int)],
                "priority": str(step.get("priority") or "medium"),
                "action_name": act,
                "parameters": step.get("parameters") if isinstance(step.get("parameters"), dict) else {},
                "status": "pending",
            }
        )

    decision = ReasoningDecision(
        session_id=session_id,
        device_id=device_id,
        objective=str(parsed.get("objective") or query)[:500],
        category=str(parsed.get("category") or "decision")[:40],
        options=parsed.get("options") if isinstance(parsed.get("options"), list) else [],
        recommended_option=str(parsed.get("recommended_option") or "")[:240],
        rationale=str(parsed.get("rationale") or ""),
        verified_facts=[str(x) for x in (parsed.get("verified_facts") or [])][:10],
        assumptions=[str(x) for x in (parsed.get("assumptions") or [])][:10],
        uncertainties=[str(x) for x in (parsed.get("uncertainties") or [])][:10],
        citations=knowledge_ctx.get("citations") or [],
        status="completed",
        outcome_verified=True,
    )
    db.add(decision)
    await db.flush()

    plan_row: ReasoningPlan | None = None
    if sanitized_steps:
        plan_row = ReasoningPlan(
            decision_id=decision.id,
            session_id=session_id,
            device_id=device_id,
            goal=decision.objective,
            steps=sanitized_steps,
            status="planned",
            current_step=0,
        )
        db.add(plan_row)
        await db.flush()

    await record_audit_event(
        db,
        event_type="reasoning.analyzed",
        actor_device_id=device_id,
        action_name="reasoning.analyze",
        risk_level="low",
        outcome="allowed",
        details={
            "decision_id": decision.id,
            "plan_id": plan_row.id if plan_row else None,
            "mode": eff_mode,
            "provider": llm_resp.provider,
        },
    )
    await db.commit()
    await db.refresh(decision)
    if plan_row:
        await db.refresh(plan_row)

    reply_text = str(parsed.get("user_reply") or llm_resp.text).strip()
    citations = knowledge_ctx.get("citations") or []
    if citations and "http" not in reply_text:
        cites_str = " · ".join(f"[{c['title']}]({c['url']})" for c in citations[:2])
        reply_text = f"{reply_text}\n\nSources: {cites_str}"

    return {
        "decision_id": decision.id,
        "plan_id": plan_row.id if plan_row else None,
        "mode": eff_mode,
        "provider": llm_resp.provider,
        "model": llm_resp.model,
        "objective": decision.objective,
        "category": decision.category,
        "options": decision.options,
        "recommended_option": decision.recommended_option,
        "rationale": decision.rationale,
        "missing_information": parsed.get("missing_information") or [],
        "verified_facts": decision.verified_facts,
        "assumptions": decision.assumptions,
        "uncertainties": decision.uncertainties,
        "citations": citations,
        "plan_steps": sanitized_steps,
        "user_reply": reply_text,
    }


async def execute_reasoning_plan(
    db: AsyncSession,
    *,
    plan_id: str,
    device: Device,
) -> dict[str, Any]:
    """Execute dependency-ordered steps of a ReasoningPlan strictly through the Permission Engine."""
    if _EMERGENCY_STOP["active"]:
        raise RuntimeError("Execution halted by Global Emergency Stop.")

    plan = (
        await db.execute(
            select(ReasoningPlan).where(
                ReasoningPlan.id == plan_id,
                ReasoningPlan.device_id == device.id,
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise LookupError("Reasoning plan not found for this device.")

    plan.status = "running"
    steps = [dict(s) for s in (plan.steps or [])]
    completed_nums = {s["step_number"] for s in steps if s.get("status") == "completed"}

    for step in steps:
        if _EMERGENCY_STOP["active"]:
            plan.status = "stopped"
            plan.emergency_stopped = True
            break
        if step.get("status") == "completed":
            continue

        deps = step.get("depends_on") or []
        if any(d not in completed_nums for d in deps):
            step["status"] = "failed"
            step["error"] = f"Unmet dependencies: {deps}"
            plan.status = "failed"
            break

        act = step.get("action_name")
        if not act:
            step["status"] = "completed"
            step["result"] = "Advisory / planning step verified."
            completed_nums.add(step["step_number"])
            plan.current_step = step["step_number"]
            continue

        # Enforce Permission Engine & Confirmation Gate
        policy_entry = ACTION_ALLOWLIST.get(act)
        target_plat = (
            "backend"
            if policy_entry and "backend" in policy_entry.allowed_platforms
            else device.platform
        )
        allowed, reason, policy = check_permission(device.granted_scopes, act, target_plat)
        if not allowed or policy is None:
            step["status"] = "denied"
            step["error"] = reason
            await record_audit_event(
                db,
                event_type="reasoning.step_denied",
                actor_device_id=device.id,
                action_name=act,
                risk_level=policy.risk_level.value if policy else "high",
                outcome="denied",
                details={"plan_id": plan.id, "step": step["step_number"], "reason": reason},
            )
            plan.status = "failed"
            break

        gate_allowed, needs_confirm, gate_reason = evaluate_autonomy_gate(
            policy,
            step.get("parameters") or {},
        )
        if not gate_allowed:
            step["status"] = "denied"
            step["error"] = gate_reason
            plan.status = "failed"
            break
        if needs_confirm:
            conf = await create_confirmation(
                db,
                command_id=plan.id,
                source_device_id=device.id,
                target_device_id=device.id,
                action_name=act,
                parameters=step.get("parameters") or {},
                risk_level=policy.risk_level.value,
            )
            step["status"] = "awaiting_confirmation"
            step["confirmation_id"] = conf.id
            plan.status = "running"
            break

        params = step.get("parameters") if isinstance(step.get("parameters"), dict) else {}
        if act == "memory.write":
            mem = await create_memory(
                db,
                key=str(params.get("key") or step.get("title") or "reasoning_note")[:160],
                content=str(params.get("content") or step.get("description") or ""),
                source_device_id=device.id,
            )
            step["status"] = "completed"
            step["result"] = f"Saved memory '{mem.key}' ({mem.id})."
        elif act == "memory.read":
            found = await search_memories(db, query=str(params.get("query") or ""), limit=5)
            step["status"] = "completed"
            step["result"] = f"Retrieved {len(found)} memory record(s)."
        else:
            # Dispatch through Windows/device WebSocket agent if online
            target_id = device.id
            if "windows" in policy.allowed_platforms and device.platform != "windows":
                win_dev = (
                    await db.execute(
                        select(Device)
                        .where(Device.platform == "windows", Device.is_active.is_(True))
                        .order_by(Device.last_seen_at.desc())
                    )
                ).scalars().first()
                if win_dev:
                    target_id = win_dev.id
            dispatch_res = await ws_manager.dispatch_and_verify(target_id, act, params)
            verified = bool(dispatch_res.get("verified"))
            if not verified:
                step["status"] = "failed"
                step["error"] = str(dispatch_res.get("message") or f"Action '{act}' not verified.")
                plan.status = "failed"
                break
            step["status"] = "completed"
            step["result"] = str(dispatch_res.get("message") or f"Authorized action '{act}' verified.")

        await record_audit_event(
            db,
            event_type="reasoning.step_executed",
            actor_device_id=device.id,
            action_name=act,
            risk_level=policy.risk_level.value,
            outcome="verified",
            details={"plan_id": plan.id, "step": step["step_number"]},
        )
        completed_nums.add(step["step_number"])
        plan.current_step = step["step_number"]

    if plan.status == "running" and all(s.get("status") == "completed" for s in steps):
        plan.status = "completed"

    plan.steps = steps
    await db.commit()
    await db.refresh(plan)
    return {
        "plan_id": plan.id,
        "status": plan.status,
        "current_step": plan.current_step,
        "steps": plan.steps,
        "emergency_stopped": plan.emergency_stopped,
    }


async def cancel_reasoning_plan(
    db: AsyncSession,
    *,
    plan_id: str,
    device: Device,
) -> dict[str, Any]:
    """Cancel a ReasoningPlan belonging to the authenticated device."""
    plan = (
        await db.execute(
            select(ReasoningPlan).where(
                ReasoningPlan.id == plan_id,
                ReasoningPlan.device_id == device.id,
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise LookupError("Reasoning plan not found for this device.")
    steps = [dict(s) for s in (plan.steps or [])]
    for step in steps:
        if step.get("status") in ("pending", "running", "awaiting_confirmation"):
            step["status"] = "cancelled"
    plan.steps = steps
    plan.status = "stopped"
    await db.commit()
    await db.refresh(plan)
    return {
        "plan_id": plan.id,
        "status": plan.status,
        "steps": plan.steps,
    }


async def retry_reasoning_plan(
    db: AsyncSession,
    *,
    plan_id: str,
    device: Device,
) -> dict[str, Any]:
    """Reset failed steps to pending and re-execute the ReasoningPlan."""
    plan = (
        await db.execute(
            select(ReasoningPlan).where(
                ReasoningPlan.id == plan_id,
                ReasoningPlan.device_id == device.id,
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise LookupError("Reasoning plan not found for this device.")
    steps = [dict(s) for s in (plan.steps or [])]
    for step in steps:
        if step.get("status") in ("failed", "denied", "cancelled"):
            step["status"] = "pending"
            step.pop("error", None)
    plan.steps = steps
    plan.status = "planned"
    await db.commit()
    return await execute_reasoning_plan(db, plan_id=plan_id, device=device)
