"""Semantic vector + SQLite FTS5 hybrid indexing and Knowledge Graph linking."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import KnowledgeItem, KnowledgeRelation

EMBEDDING_DIM = 128


def compute_embedding(content: str) -> list[float]:
    """Compute a deterministic 128-dim L2-normalized semantic vector from word + char trigrams."""
    vec = [0.0] * EMBEDDING_DIM
    cleaned = re.sub(r"[^a-z0-9\u0900-\u0dff\s]", " ", content.lower())
    tokens = [t for t in cleaned.split() if len(t) >= 2]
    if not tokens:
        return vec

    features: list[str] = []
    for tok in tokens:
        features.append(f"w:{tok}")
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                features.append(f"c:{tok[i:i+3]}")

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 5) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


async def ensure_fts_table(db: AsyncSession) -> None:
    """Create SQLite FTS5 virtual table for full-text keyword search if using SQLite."""
    try:
        await db.execute(
            text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5("
                "knowledge_id UNINDEXED, title, topic, summary, facts_text)"
            )
        )
        await db.commit()
    except Exception:
        # Non-SQLite backends skip FTS5 gracefully and use SQL LIKE + vector similarity
        await db.rollback()


async def sync_fts_item(db: AsyncSession, item: KnowledgeItem) -> None:
    """Insert or replace an item in the SQLite FTS5 index."""
    try:
        await ensure_fts_table(db)
        await db.execute(
            text("DELETE FROM knowledge_fts WHERE knowledge_id = :kid"),
            {"kid": item.id},
        )
        await db.execute(
            text(
                "INSERT INTO knowledge_fts (knowledge_id, title, topic, summary, facts_text) "
                "VALUES (:kid, :title, :topic, :summary, :facts)"
            ),
            {
                "kid": item.id,
                "title": item.title,
                "topic": item.topic,
                "summary": item.summary,
                "facts": " ".join(item.facts or []),
            },
        )
    except Exception:
        pass


async def delete_fts_item(db: AsyncSession, knowledge_id: str) -> None:
    try:
        await db.execute(
            text("DELETE FROM knowledge_fts WHERE knowledge_id = :kid"),
            {"kid": knowledge_id},
        )
    except Exception:
        pass


async def hybrid_search(
    db: AsyncSession,
    query: str,
    *,
    limit: int = 6,
    category_slug: str | None = None,
) -> list[dict[str, Any]]:
    """Combine FTS5 keyword matching and semantic vector cosine similarity."""
    q_vec = compute_embedding(query)
    q_tokens = [t for t in re.findall(r"[a-z0-9\u0900-\u0dff]{2,}", query.lower())]

    fts_scores: dict[str, float] = {}
    if q_tokens:
        try:
            await ensure_fts_table(db)
            fts_query = " OR ".join(f'"{tok}"' for tok in q_tokens[:8])
            rows = (
                await db.execute(
                    text(
                        "SELECT knowledge_id, bm25(knowledge_fts) AS rank "
                        "FROM knowledge_fts WHERE knowledge_fts MATCH :q LIMIT 30"
                    ),
                    {"q": fts_query},
                )
            ).all()
            for kid, rank in rows:
                # bm25 returns negative values in SQLite (smaller = better match)
                fts_scores[str(kid)] = 1.0 / (1.0 + max(0.0, float(-rank)))
        except Exception:
            pass

    stmt = select(KnowledgeItem).where(KnowledgeItem.status != "archived")
    if category_slug:
        stmt = stmt.where(KnowledgeItem.category_slug == category_slug)
    items = (await db.execute(stmt)).scalars().all()

    scored: list[tuple[float, KnowledgeItem]] = []
    for item in items:
        sem = cosine_similarity(q_vec, item.embedding_ref or [])
        kw = fts_scores.get(item.id, 0.0)
        if kw == 0.0 and q_tokens:
            blob = f"{item.title} {item.topic} {item.summary}".lower()
            hits = sum(1 for t in q_tokens if t in blob)
            kw = hits / max(1, len(q_tokens))
        score = 0.6 * sem + 0.4 * kw
        if item.status == "outdated":
            score *= 0.65
        if score >= 0.14 or kw >= 0.35:
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "item": item,
            "score": round(score, 4),
        }
        for score, item in scored[:limit]
    ]


async def link_knowledge_relations(
    db: AsyncSession,
    item: KnowledgeItem,
    *,
    conflicts: list[str] | None = None,
) -> list[KnowledgeRelation]:
    """Connect newly stored knowledge to related concepts, hierarchies, and contradictions."""
    existing = (
        await db.execute(
            select(KnowledgeItem).where(KnowledgeItem.id != item.id, KnowledgeItem.status == "active")
        )
    ).scalars().all()
    created_rels: list[KnowledgeRelation] = []
    related_ids: list[str] = list(item.related_ids or [])

    for other in existing:
        sim = cosine_similarity(item.embedding_ref or [], other.embedding_ref or [])
        same_cat = item.category_slug == other.category_slug
        if sim >= 0.32 or (same_cat and sim >= 0.18):
            rel_type = "contradiction" if conflicts else ("hierarchy" if same_cat else "related")
            rel = KnowledgeRelation(
                source_id=item.id,
                target_id=other.id,
                relation_type=rel_type,
                weight=round(sim, 3),
                notes="; ".join(conflicts) if conflicts else f"Semantic similarity {sim:.2f}",
            )
            db.add(rel)
            created_rels.append(rel)
            if other.id not in related_ids:
                related_ids.append(other.id)
            if len(created_rels) >= 5:
                break

    item.related_ids = related_ids[:10]
    await db.commit()
    return created_rels
