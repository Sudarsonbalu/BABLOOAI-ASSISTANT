"""Strictly isolated per-user/device Personal Knowledge Profile service."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import PersonalKnowledgeProfile
from app.security.audit import record_audit_event


def _serialize_profile(profile: PersonalKnowledgeProfile) -> dict[str, Any]:
    return {
        "id": profile.id,
        "owner_device_id": profile.owner_device_id,
        "name": profile.name,
        "preferred_language": profile.preferred_language,
        "skills": profile.skills,
        "interests": profile.interests,
        "professional_profile": profile.professional_profile,
        "projects": profile.projects,
        "learning_goals": profile.learning_goals,
        "preferences": profile.preferences,
        "user_facts": profile.user_facts,
        "consent_granted": profile.consent_granted,
        "updated_at": profile.updated_at.isoformat() if profile.updated_at else None,
    }


async def get_personal_profile(db: AsyncSession, owner_device_id: str) -> dict[str, Any]:
    """Return ONLY the authenticated device/user's own personal knowledge profile."""
    profile = (
        await db.execute(
            select(PersonalKnowledgeProfile).where(
                PersonalKnowledgeProfile.owner_device_id == owner_device_id
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        return {
            "id": None,
            "owner_device_id": owner_device_id,
            "name": "",
            "preferred_language": "auto",
            "skills": [],
            "interests": [],
            "professional_profile": "",
            "projects": [],
            "learning_goals": [],
            "preferences": {},
            "user_facts": [],
            "consent_granted": False,
            "updated_at": None,
        }
    return _serialize_profile(profile)


async def upsert_personal_profile(
    db: AsyncSession,
    *,
    owner_device_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or update a user's personal knowledge profile (requires consent_granted=True to store facts)."""
    profile = (
        await db.execute(
            select(PersonalKnowledgeProfile).where(
                PersonalKnowledgeProfile.owner_device_id == owner_device_id
            )
        )
    ).scalar_one_or_none()
    consent = bool(payload.get("consent_granted", profile.consent_granted if profile else False))
    if not consent:
        raise PermissionError("Explicit consent (consent_granted=true) is required to store personal knowledge.")

    if profile is None:
        profile = PersonalKnowledgeProfile(owner_device_id=owner_device_id, consent_granted=True)
        db.add(profile)

    profile.consent_granted = True
    if "name" in payload:
        profile.name = str(payload["name"])[:120]
    if "preferred_language" in payload:
        profile.preferred_language = str(payload["preferred_language"])[:32]
    if "skills" in payload and isinstance(payload["skills"], list):
        profile.skills = [str(x).strip() for x in payload["skills"] if str(x).strip()][:50]
    if "interests" in payload and isinstance(payload["interests"], list):
        profile.interests = [str(x).strip() for x in payload["interests"] if str(x).strip()][:50]
    if "professional_profile" in payload:
        profile.professional_profile = str(payload["professional_profile"])[:2000]
    if "projects" in payload and isinstance(payload["projects"], list):
        profile.projects = [str(x).strip() for x in payload["projects"] if str(x).strip()][:50]
    if "learning_goals" in payload and isinstance(payload["learning_goals"], list):
        profile.learning_goals = [str(x).strip() for x in payload["learning_goals"] if str(x).strip()][:50]
    if "preferences" in payload and isinstance(payload["preferences"], dict):
        profile.preferences = payload["preferences"]
    if "user_facts" in payload and isinstance(payload["user_facts"], list):
        profile.user_facts = [str(x).strip() for x in payload["user_facts"] if str(x).strip()][:100]

    await record_audit_event(
        db,
        event_type="personal_profile.updated",
        actor_device_id=owner_device_id,
        action_name="knowledge.profile.write",
        risk_level="low",
        outcome="allowed",
        details={"owner_device_id": owner_device_id},
    )
    await db.commit()
    await db.refresh(profile)
    return _serialize_profile(profile)


async def delete_personal_profile(db: AsyncSession, *, owner_device_id: str) -> bool:
    """Delete ONLY the authenticated device/user's own personal knowledge profile."""
    profile = (
        await db.execute(
            select(PersonalKnowledgeProfile).where(
                PersonalKnowledgeProfile.owner_device_id == owner_device_id
            )
        )
    ).scalar_one_or_none()
    if profile is None:
        return False
    await db.delete(profile)
    await record_audit_event(
        db,
        event_type="personal_profile.deleted",
        actor_device_id=owner_device_id,
        action_name="knowledge.profile.delete",
        risk_level="low",
        outcome="allowed",
        details={"owner_device_id": owner_device_id},
    )
    await db.commit()
    return True
