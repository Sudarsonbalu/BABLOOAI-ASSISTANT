"""User-controlled persistent memory store and conversation history."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import ConversationTurn, MemoryItem


async def create_memory(
    db: AsyncSession,
    *,
    key: str,
    content: str,
    scope: str = "global",
    category: str = "fact",
    tags: list[str] | None = None,
    retention_policy: str = "persistent",
    source_device_id: str | None = None,
) -> MemoryItem:
    """Create a user-controlled memory item."""
    item = MemoryItem(
        scope=scope,
        category=category,
        key=key,
        content=content,
        tags=tags or [],
        retention_policy=retention_policy,
        source_device_id=source_device_id,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def search_memories(
    db: AsyncSession,
    *,
    query: str | None = None,
    scope: str | None = None,
    category: str | None = None,
    limit: int = 25,
) -> list[MemoryItem]:
    """Search memories by keyword across key and content, optionally filtered by scope/category."""
    stmt = select(MemoryItem).order_by(desc(MemoryItem.updated_at)).limit(limit)
    if scope:
        stmt = stmt.where(MemoryItem.scope == scope)
    if category:
        stmt = stmt.where(MemoryItem.category == category)
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                MemoryItem.key.ilike(pattern),
                MemoryItem.content.ilike(pattern),
            )
        )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def delete_memory(db: AsyncSession, memory_id: str) -> bool:
    """Permanently delete a specific memory item."""
    stmt = delete(MemoryItem).where(MemoryItem.id == memory_id)
    result = await db.execute(stmt)
    await db.commit()
    return (result.rowcount or 0) > 0


async def export_memories(db: AsyncSession, scope: str | None = None) -> list[dict[str, Any]]:
    """Export user memories as portable JSON-serializable dictionaries."""
    items = await search_memories(db, scope=scope, limit=1000)
    return [
        {
            "id": m.id,
            "scope": m.scope,
            "category": m.category,
            "key": m.key,
            "content": m.content,
            "tags": m.tags,
            "retention_policy": m.retention_policy,
            "created_at": m.created_at.isoformat(),
            "updated_at": m.updated_at.isoformat(),
        }
        for m in items
    ]


async def add_conversation_turn(
    db: AsyncSession,
    *,
    session_id: str,
    device_id: str,
    role: str,
    content: str,
    language: str = "en",
    meta: dict[str, Any] | None = None,
) -> ConversationTurn:
    """Record a conversation turn for multi-turn context."""
    turn = ConversationTurn(
        session_id=session_id,
        device_id=device_id,
        role=role,
        language=language,
        content=content,
        meta=meta or {},
    )
    db.add(turn)
    await db.commit()
    return turn


async def get_recent_turns(
    db: AsyncSession,
    *,
    session_id: str,
    limit: int = 10,
) -> list[ConversationTurn]:
    """Retrieve recent conversation turns in chronological order."""
    stmt = (
        select(ConversationTurn)
        .where(ConversationTurn.session_id == session_id)
        .order_by(desc(ConversationTurn.created_at))
        .limit(limit)
    )
    result = await db.execute(stmt)
    turns = list(result.scalars().all())
    turns.reverse()
    return turns
