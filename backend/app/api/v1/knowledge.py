"""Authenticated Knowledge Intelligence, Scheduler & Personal Profile API endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.providers import get_llm_router
from app.db.models.entities import (
    Device,
    KnowledgeCategory,
    KnowledgeItem,
    KnowledgeRelation,
    KnowledgeTask,
)
from app.db.session import get_db
from app.knowledge.indexer import hybrid_search
from app.knowledge.personal import (
    delete_personal_profile,
    get_personal_profile,
    upsert_personal_profile,
)
from app.knowledge.scheduler import knowledge_scheduler
from app.knowledge.service import learn_topic, remove_knowledge_item
from app.knowledge.taxonomy import ensure_default_taxonomy
from app.security.auth import get_current_device

knowledge_router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])
_router = get_llm_router()


class TopicRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=200)
    schedule_mode: str = Field(default="manual")


class ScheduleModeRequest(BaseModel):
    schedule_mode: str = Field(..., pattern="^(manual|daily|weekly|topic)$")


class PersonalProfileUpdateRequest(BaseModel):
    consent_granted: bool = False
    name: str | None = None
    preferred_language: str | None = None
    skills: list[str] | None = None
    interests: list[str] | None = None
    professional_profile: str | None = None
    projects: list[str] | None = None
    learning_goals: list[str] | None = None
    preferences: dict[str, Any] | None = None
    user_facts: list[str] | None = None


def _serialize_item(item: KnowledgeItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "topic": item.topic,
        "category_slug": item.category_slug,
        "summary": item.summary,
        "facts": item.facts,
        "source_url": item.source_url,
        "publisher": item.publisher,
        "published_at": item.published_at,
        "collected_at": item.collected_at.isoformat() if item.collected_at else None,
        "verified_at": item.verified_at.isoformat() if item.verified_at else None,
        "reliability_status": item.reliability_status,
        "related_ids": item.related_ids,
        "status": item.status,
    }


@knowledge_router.get("/status")
async def get_knowledge_status(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _ = current_device
    await ensure_default_taxonomy(db)
    total_items = (await db.execute(select(func.count(KnowledgeItem.id)))).scalar() or 0
    items = (await db.execute(select(KnowledgeItem))).scalars().all()
    total_facts = sum(len(it.facts or []) for it in items)
    verified_items = sum(
        1 for it in items if it.reliability_status in ("verified_multi_source", "verified_single_source")
    )
    categories_count = (await db.execute(select(func.count(KnowledgeCategory.id)))).scalar() or 0
    failed_tasks = (
        await db.execute(select(func.count(KnowledgeTask.id)).where(KnowledgeTask.status == "failed"))
    ).scalar() or 0
    return {
        "total_documents": total_items,
        "total_facts": total_facts,
        "verified_documents": verified_items,
        "categories_count": categories_count,
        "failed_tasks_count": failed_tasks,
        "scheduler": knowledge_scheduler.status(),
    }


@knowledge_router.get("/categories")
async def list_categories(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _ = current_device
    cats = await ensure_default_taxonomy(db)
    return [
        {
            "id": c.id,
            "name": c.name,
            "slug": c.slug,
            "parent_id": c.parent_id,
            "description": c.description,
            "auto_suggested": c.auto_suggested,
        }
        for c in cats
    ]


@knowledge_router.get("/items")
async def list_knowledge_items(
    limit: int = Query(default=30, ge=1, le=200),
    category_slug: str | None = Query(default=None),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _ = current_device
    stmt = select(KnowledgeItem).order_by(KnowledgeItem.updated_at.desc()).limit(limit)
    if category_slug:
        stmt = stmt.where(KnowledgeItem.category_slug == category_slug)
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_item(r) for r in rows]


@knowledge_router.get("/search")
async def search_knowledge_endpoint(
    q: str = Query(..., min_length=1),
    category_slug: str | None = Query(default=None),
    limit: int = Query(default=10, ge=1, le=50),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _ = current_device
    hits = await hybrid_search(db, q, limit=limit, category_slug=category_slug)
    return [{**_serialize_item(h["item"]), "score": h["score"]} for h in hits]


@knowledge_router.post("/learn")
async def learn_topic_endpoint(
    body: TopicRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await learn_topic(
        db,
        topic=body.topic,
        router=_router,
        actor_device_id=current_device.id,
        force_update=False,
    )


@knowledge_router.post("/update")
async def update_topic_endpoint(
    body: TopicRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await learn_topic(
        db,
        topic=body.topic,
        router=_router,
        actor_device_id=current_device.id,
        force_update=True,
    )


@knowledge_router.delete("/items/{knowledge_id}")
async def delete_knowledge_endpoint(
    knowledge_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    deleted = await remove_knowledge_item(
        db, knowledge_id=knowledge_id, actor_device_id=current_device.id
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge item not found.")
    return {"deleted": True, "id": knowledge_id}


@knowledge_router.get("/relations/{knowledge_id}")
async def get_knowledge_relations(
    knowledge_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _ = current_device
    rows = (
        await db.execute(
            select(KnowledgeRelation).where(
                (KnowledgeRelation.source_id == knowledge_id)
                | (KnowledgeRelation.target_id == knowledge_id)
            )
        )
    ).scalars().all()
    return [
        {
            "id": r.id,
            "source_id": r.source_id,
            "target_id": r.target_id,
            "relation_type": r.relation_type,
            "weight": r.weight,
            "notes": r.notes,
        }
        for r in rows
    ]


@knowledge_router.get("/export")
async def export_knowledge(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _ = current_device
    items = (await db.execute(select(KnowledgeItem))).scalars().all()
    return {"count": len(items), "items": [_serialize_item(it) for it in items]}


@knowledge_router.get("/tasks")
async def list_knowledge_tasks(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _ = current_device
    rows = (
        await db.execute(select(KnowledgeTask).order_by(KnowledgeTask.created_at.desc()).limit(50))
    ).scalars().all()
    return [
        {
            "id": t.id,
            "topic": t.topic,
            "task_type": t.task_type,
            "schedule_mode": t.schedule_mode,
            "status": t.status,
            "attempts": t.attempts,
            "last_error": t.last_error,
            "result_summary": t.result_summary,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in rows
    ]


@knowledge_router.post("/scheduler/start")
async def scheduler_start(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return knowledge_scheduler.start()


@knowledge_router.post("/scheduler/pause")
async def scheduler_pause(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return knowledge_scheduler.pause()


@knowledge_router.post("/scheduler/resume")
async def scheduler_resume(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return knowledge_scheduler.resume()


@knowledge_router.post("/scheduler/stop")
async def scheduler_stop(current_device: Device = Depends(get_current_device)) -> dict[str, Any]:
    _ = current_device
    return await knowledge_scheduler.stop()


@knowledge_router.post("/scheduler/schedule")
async def scheduler_set_mode(
    body: ScheduleModeRequest,
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    _ = current_device
    knowledge_scheduler.schedule_mode = body.schedule_mode
    return knowledge_scheduler.status()


@knowledge_router.post("/scheduler/run-now")
async def scheduler_run_now(
    body: TopicRequest | None = None,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if body and body.topic.strip():
        res = await learn_topic(
            db,
            topic=body.topic.strip(),
            router=_router,
            actor_device_id=current_device.id,
            force_update=True,
        )
        return {"ran": True, "result": res, "scheduler": knowledge_scheduler.status()}
    run_res = await knowledge_scheduler.run_pending_once()
    return {"ran": run_res.get("executed", False), "result": run_res, "scheduler": knowledge_scheduler.status()}


@knowledge_router.get("/profile")
async def get_my_personal_profile(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await get_personal_profile(db, current_device.id)


@knowledge_router.put("/profile")
async def update_my_personal_profile(
    body: PersonalProfileUpdateRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await upsert_personal_profile(
            db, owner_device_id=current_device.id, payload=body.model_dump(exclude_none=True)
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@knowledge_router.delete("/profile")
async def delete_my_personal_profile(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    deleted = await delete_personal_profile(db, owner_device_id=current_device.id)
    return {"deleted": deleted}
