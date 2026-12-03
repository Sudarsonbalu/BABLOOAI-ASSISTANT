"""High-level Knowledge Acquisition, Deduplication, Verification & Retrieval Service."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.providers import LLMRouter
from app.db.models.entities import KnowledgeItem, utc_now
from app.knowledge.acquisition import AcquiredSource, search_trusted_sources
from app.knowledge.indexer import (
    compute_embedding,
    delete_fts_item,
    hybrid_search,
    link_knowledge_relations,
    sync_fts_item,
)
from app.knowledge.taxonomy import ensure_default_taxonomy, suggest_category_if_needed
from app.knowledge.verifier import (
    ExtractedKnowledge,
    extract_knowledge_with_ai,
    verify_source_reliability,
)
from app.security.audit import record_audit_event

logger = logging.getLogger("babloo.knowledge.service")

_TIME_SENSITIVE_RE = re.compile(
    r"\b(latest|recent|today|now|current|currently|2025|2026|news|update|new|version|release|price|weather|score)\b",
    re.IGNORECASE,
)


def is_time_sensitive_query(query: str) -> bool:
    return bool(_TIME_SENSITIVE_RE.search(query))


async def store_acquired_knowledge(
    db: AsyncSession,
    *,
    topic: str,
    sources: list[AcquiredSource],
    router: LLMRouter | None = None,
    actor_device_id: str = "system_scheduler",
    force_update: bool = False,
) -> dict[str, Any]:
    """Extract, deduplicate, verify across sources, classify, and index acquired documents."""
    await ensure_default_taxonomy(db)
    if not sources:
        return {"stored": [], "duplicates": 0, "updated": 0, "conflicts": []}

    extracted_list: list[ExtractedKnowledge] = []
    for src in sources:
        ext = await extract_knowledge_with_ai(topic, src, router=router)
        extracted_list.append(ext)

    reliability, conflicts = verify_source_reliability(sources, extracted_list)
    review_days = get_settings().knowledge_default_review_days
    now = utc_now()

    stored_items: list[KnowledgeItem] = []
    duplicates = 0
    updated = 0

    # Mark older same-topic items as outdated once per batch if newer evidence arrived on update
    if force_update and sources:
        from sqlalchemy import func

        old_items = (
            await db.execute(
                select(KnowledgeItem).where(
                    func.lower(KnowledgeItem.topic) == topic.strip().lower(),
                    KnowledgeItem.status == "active",
                )
            )
        ).scalars().all()
        incoming_urls = {s.normalized_url for s in sources}
        for old in old_items:
            if old.normalized_url not in incoming_urls:
                old.status = "outdated"
                old.reliability_status = "outdated"

    for src, ext in zip(sources, extracted_list):
        # 1. Deduplicate by normalized URL or content hash
        existing_by_url = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.normalized_url == src.normalized_url)
            )
        ).scalar_one_or_none()
        existing_by_hash = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.content_hash == ext.content_hash)
            )
        ).scalar_one_or_none()

        if existing_by_url is not None:
            if not force_update and existing_by_url.content_hash == ext.content_hash:
                duplicates += 1
                continue
            existing_by_url.summary = ext.summary
            existing_by_url.facts = ext.facts
            existing_by_url.content_hash = ext.content_hash
            existing_by_url.verified_at = now
            existing_by_url.reliability_status = reliability
            existing_by_url.review_at = now + timedelta(days=review_days)
            existing_by_url.embedding_ref = compute_embedding(f"{ext.title} {ext.summary} {' '.join(ext.facts)}")
            existing_by_url.status = "active"
            await sync_fts_item(db, existing_by_url)
            await db.commit()
            stored_items.append(existing_by_url)
            updated += 1
            continue

        if existing_by_hash is not None and not force_update:
            duplicates += 1
            continue

        cat_slug = await suggest_category_if_needed(
            db, topic=topic, title=ext.title, summary=ext.summary
        )
        emb = compute_embedding(f"{ext.title} {topic} {ext.summary} {' '.join(ext.facts)}")

        item = KnowledgeItem(
            title=ext.title,
            topic=topic,
            category_slug=cat_slug,
            summary=ext.summary,
            facts=ext.facts,
            source_url=src.url,
            normalized_url=src.normalized_url,
            publisher=src.publisher,
            published_at=src.published_at,
            collected_at=now,
            verified_at=now,
            reliability_status=reliability,
            content_hash=ext.content_hash,
            embedding_ref=emb,
            review_at=now + timedelta(days=review_days),
            related_ids=[],
            status="active",
        )
        db.add(item)
        await db.flush()
        await sync_fts_item(db, item)
        await db.commit()
        await db.refresh(item)
        await link_knowledge_relations(db, item, conflicts=conflicts if conflicts else None)
        stored_items.append(item)

    if stored_items:
        await record_audit_event(
            db,
            event_type="knowledge.acquired",
            actor_device_id=actor_device_id,
            action_name="knowledge.learn",
            risk_level="low",
            outcome="allowed",
            details={
                "topic": topic,
                "stored_count": len(stored_items),
                "duplicates": duplicates,
                "updated": updated,
                "reliability": reliability,
            },
        )
        await db.commit()

    return {
        "stored": stored_items,
        "duplicates": duplicates,
        "updated": updated,
        "reliability": reliability,
        "conflicts": conflicts,
    }


async def learn_topic(
    db: AsyncSession,
    *,
    topic: str,
    router: LLMRouter | None = None,
    actor_device_id: str = "system_scheduler",
    force_update: bool = False,
) -> dict[str, Any]:
    """Discover, fetch, verify, and index knowledge for a given topic."""
    sources = await search_trusted_sources(topic)
    if not sources:
        return {
            "topic": topic,
            "stored_count": 0,
            "duplicates": 0,
            "updated": 0,
            "reliability": "unverified",
            "conflicts": [],
            "items": [],
            "message": f"No accessible public sources found for '{topic}'.",
        }
    res = await store_acquired_knowledge(
        db,
        topic=topic,
        sources=sources,
        router=router,
        actor_device_id=actor_device_id,
        force_update=force_update,
    )
    items = res["stored"]
    return {
        "topic": topic,
        "stored_count": len(items),
        "duplicates": res["duplicates"],
        "updated": res["updated"],
        "reliability": res.get("reliability", "unverified"),
        "conflicts": res.get("conflicts", []),
        "items": [
            {
                "id": it.id,
                "title": it.title,
                "category_slug": it.category_slug,
                "summary": it.summary,
                "facts": it.facts,
                "source_url": it.source_url,
                "publisher": it.publisher,
                "reliability_status": it.reliability_status,
            }
            for it in items
        ],
    }


async def retrieve_knowledge_context(
    db: AsyncSession,
    *,
    query: str,
    router: LLMRouter | None = None,
    allow_live_fetch: bool = True,
    actor_device_id: str = "system",
) -> dict[str, Any]:
    """
    Retrieve relevant knowledge from memory first; if time-sensitive or missing,
    query trusted sources, verify, store, and return structured citations + epistemic labels.
    """
    hits = await hybrid_search(db, query, limit=4)
    time_sensitive = is_time_sensitive_query(query)
    now = utc_now()

    needs_refresh = False
    if not hits:
        needs_refresh = True
    elif time_sensitive:
        newest = hits[0]["item"]
        age = now - (newest.verified_at or newest.collected_at).replace(tzinfo=timezone.utc)
        if age > timedelta(hours=6):
            needs_refresh = True

    live_fetched = False
    if allow_live_fetch and needs_refresh and get_settings().knowledge_enabled:
        learned = await learn_topic(
            db,
            topic=query[:140],
            router=router,
            actor_device_id=actor_device_id,
            force_update=time_sensitive,
        )
        if learned["stored_count"] > 0:
            live_fetched = True
            hits = await hybrid_search(db, query, limit=4)

    known_facts: list[str] = []
    verified_current: list[str] = []
    conflicting: list[str] = []
    unverified: list[str] = []
    citations: list[dict[str, str]] = []

    for h in hits:
        item: KnowledgeItem = h["item"]
        citations.append(
            {
                "id": item.id,
                "title": item.title,
                "url": item.source_url,
                "publisher": item.publisher,
                "reliability_status": item.reliability_status,
            }
        )
        facts_str = "; ".join((item.facts or [])[:3]) or item.summary
        if item.reliability_status == "conflicting":
            conflicting.append(f"{item.title}: {facts_str}")
        elif item.reliability_status in ("verified_multi_source", "verified_single_source"):
            if live_fetched or time_sensitive:
                verified_current.append(f"{item.title}: {facts_str}")
            else:
                known_facts.append(f"{item.title}: {facts_str}")
        else:
            unverified.append(f"{item.title}: {facts_str}")

    return {
        "hits": hits,
        "live_fetched": live_fetched,
        "time_sensitive": time_sensitive,
        "known_facts": known_facts,
        "verified_current": verified_current,
        "conflicting": conflicting,
        "unverified": unverified,
        "citations": citations,
    }


async def remove_knowledge_item(
    db: AsyncSession,
    *,
    knowledge_id: str,
    actor_device_id: str,
) -> bool:
    item = (await db.execute(select(KnowledgeItem).where(KnowledgeItem.id == knowledge_id))).scalar_one_or_none()
    if item is None:
        return False
    await delete_fts_item(db, knowledge_id)
    await db.delete(item)
    await record_audit_event(
        db,
        event_type="knowledge.deleted",
        actor_device_id=actor_device_id,
        action_name="knowledge.delete",
        risk_level="low",
        outcome="allowed",
        details={"knowledge_id": knowledge_id, "title": item.title},
    )
    await db.commit()
    return True
