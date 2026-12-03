"""Authenticated Phase 2 Reasoning & Decision Intelligence API endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.intent import detect_language
from app.core.providers import get_llm_router
from app.db.models.entities import Device, ReasoningDecision, ReasoningPlan
from app.db.session import get_db
from app.reasoning.engine import (
    cancel_reasoning_plan,
    execute_reasoning_plan,
    get_reasoning_guard_status,
    retry_reasoning_plan,
    run_reasoning_pipeline,
    set_reasoning_emergency_stop,
)
from app.security.auth import get_current_device

reasoning_router = APIRouter(prefix="/api/v1/reasoning", tags=["reasoning"])
_router = get_llm_router()


class ReasoningAnalyzeRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=4000)
    session_id: str = Field(default="web-hud", max_length=64)
    preferred_provider: str = Field(default="auto")
    preferred_language: str = Field(default="auto")
    mode: str | None = Field(default=None)


@reasoning_router.get("/status")
async def reasoning_status(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return get_reasoning_guard_status()


@reasoning_router.post("/analyze")
async def analyze_reasoning(
    body: ReasoningAnalyzeRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")
    lang = body.preferred_language if body.preferred_language != "auto" else detect_language(body.query)
    try:
        return await run_reasoning_pipeline(
            db,
            query=body.query,
            session_id=body.session_id,
            device_id=current_device.id,
            router=_router,
            language=lang,
            preferred_provider=body.preferred_provider,
            mode=body.mode,
            allow_live_fetch=True,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@reasoning_router.get("/decisions")
async def list_decisions(
    limit: int = Query(default=20, ge=1, le=100),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(ReasoningDecision)
            .where(ReasoningDecision.device_id == current_device.id)
            .order_by(ReasoningDecision.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "objective": r.objective,
            "category": r.category,
            "options": r.options,
            "recommended_option": r.recommended_option,
            "rationale": r.rationale,
            "verified_facts": r.verified_facts,
            "assumptions": r.assumptions,
            "uncertainties": r.uncertainties,
            "citations": r.citations,
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@reasoning_router.get("/plans")
async def list_plans(
    limit: int = Query(default=20, ge=1, le=100),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(ReasoningPlan)
            .where(ReasoningPlan.device_id == current_device.id)
            .order_by(ReasoningPlan.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": p.id,
            "decision_id": p.decision_id,
            "goal": p.goal,
            "steps": p.steps,
            "status": p.status,
            "current_step": p.current_step,
            "emergency_stopped": p.emergency_stopped,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        }
        for p in rows
    ]


@reasoning_router.post("/plans/{plan_id}/execute")
async def execute_plan_endpoint(
    plan_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")
    try:
        return await execute_reasoning_plan(db, plan_id=plan_id, device=current_device)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@reasoning_router.post("/plans/{plan_id}/cancel")
async def cancel_plan_endpoint(
    plan_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await cancel_reasoning_plan(db, plan_id=plan_id, device=current_device)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@reasoning_router.post("/plans/{plan_id}/retry")
async def retry_plan_endpoint(
    plan_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")
    try:
        return await retry_reasoning_plan(db, plan_id=plan_id, device=current_device)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@reasoning_router.post("/emergency-stop")
async def emergency_stop_endpoint(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return set_reasoning_emergency_stop(True)


@reasoning_router.post("/resume")
async def resume_reasoning_endpoint(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return set_reasoning_emergency_stop(False)
