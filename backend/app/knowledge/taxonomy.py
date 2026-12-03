"""Hierarchical knowledge taxonomy and deterministic + AI-assisted classification."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import KnowledgeCategory

DEFAULT_TAXONOMY: list[dict[str, Any]] = [
    {"slug": "science", "name": "Science", "parent": None, "description": "Natural and formal sciences"},
    {"slug": "physics", "name": "Physics", "parent": "science", "description": "Matter, energy, quantum mechanics, relativity"},
    {"slug": "chemistry", "name": "Chemistry", "parent": "science", "description": "Elements, molecules, reactions"},
    {"slug": "biology", "name": "Biology", "parent": "science", "description": "Life sciences, genetics, ecosystems"},
    {"slug": "space-astronomy", "name": "Space & Astronomy", "parent": "science", "description": "Astrophysics, planets, rockets, cosmology"},
    {"slug": "mathematics", "name": "Mathematics", "parent": "science", "description": "Algebra, calculus, statistics, number theory"},
    {"slug": "medicine-health", "name": "Medicine & Health", "parent": "science", "description": "Medical science, public health, anatomy"},
    {"slug": "technology", "name": "Technology", "parent": None, "description": "Computing, software, and modern systems"},
    {"slug": "artificial-intelligence", "name": "Artificial Intelligence", "parent": "technology", "description": "ML, deep learning, LLMs, robotics"},
    {"slug": "programming", "name": "Programming", "parent": "technology", "description": "Languages, frameworks, software engineering"},
    {"slug": "cloud-computing", "name": "Cloud Computing", "parent": "technology", "description": "Distributed systems, containers, DevOps"},
    {"slug": "cybersecurity", "name": "Cybersecurity", "parent": "technology", "description": "Network security, cryptography, AppSec"},
    {"slug": "engineering", "name": "Engineering", "parent": "technology", "description": "Electrical, mechanical, aerospace, inventions"},
    {"slug": "world", "name": "World", "parent": None, "description": "History, geography, society, and current affairs"},
    {"slug": "history", "name": "History", "parent": "world", "description": "Historical events, civilizations, biographies"},
    {"slug": "geography", "name": "Geography", "parent": "world", "description": "Countries, climate, earth science"},
    {"slug": "current-affairs", "name": "Current Affairs", "parent": "world", "description": "World events, public information, government"},
    {"slug": "business-economics", "name": "Business & Economics", "parent": None, "description": "Markets, startups, macroeconomics"},
    {"slug": "education-research", "name": "Education & Research", "parent": None, "description": "Academic research, learning methods"},
    {"slug": "general-knowledge", "name": "General Knowledge", "parent": None, "description": "Broad everyday facts and reference"},
]

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "artificial-intelligence": ("artificial intelligence", "machine learning", "deep learning", "neural network", "llm", "transformer", "gemini", "openai", "gpt", "ai "),
    "programming": ("python", "javascript", "typescript", "rust", "java", "c++", "fastapi", "react", "software", "programming", "algorithm", "compiler", "api"),
    "cybersecurity": ("cybersecurity", "encryption", "vulnerability", "zero-day", "malware", "firewall", "authentication", "oauth", "xss", "ssrf"),
    "cloud-computing": ("cloud", "kubernetes", "docker", "aws", "azure", "gcp", "serverless", "microservices"),
    "engineering": ("engineering", "turbine", "semiconductor", "transistor", "robotics", "invention", "circuit", "battery"),
    "physics": ("quantum", "physics", "relativity", "photon", "particle", "thermodynamics", "electromagnetism", "gravity"),
    "space-astronomy": ("space", "nasa", "isro", "planet", "galaxy", "black hole", "astronomy", "telescope", "orbit", "mars", "moon"),
    "chemistry": ("chemistry", "molecule", "atom", "periodic table", "catalyst", "polymer"),
    "biology": ("biology", "dna", "rna", "genome", "cell", "evolution", "protein", "photosynthesis"),
    "mathematics": ("mathematics", "calculus", "linear algebra", "prime number", "theorem", "probability", "statistics"),
    "medicine-health": ("medicine", "vaccine", "clinical", "disease", "anatomy", "nutrition", "cardiology", "health"),
    "history": ("history", "empire", "century", "ancient", "war", "dynasty", "biography", "born", "independence"),
    "geography": ("geography", "continent", "ocean", "mountain", "river", "capital", "country", "climate"),
    "current-affairs": ("2025", "2026", "election", "summit", "government", "policy", "treaty", "announcement", "latest"),
    "business-economics": ("economics", "inflation", "gdp", "stock", "startup", "finance", "market", "business"),
    "education-research": ("university", "research", "arxiv", "paper", "study", "education"),
}


async def ensure_default_taxonomy(db: AsyncSession) -> list[KnowledgeCategory]:
    """Seed the hierarchical knowledge taxonomy if not yet present."""
    existing_rows = (await db.execute(select(KnowledgeCategory))).scalars().all()
    by_slug: dict[str, KnowledgeCategory] = {row.slug: row for row in existing_rows}

    created = False
    for entry in DEFAULT_TAXONOMY:
        if entry["slug"] in by_slug:
            continue
        parent_id = by_slug[entry["parent"]].id if entry["parent"] and entry["parent"] in by_slug else None
        cat = KnowledgeCategory(
            name=entry["name"],
            slug=entry["slug"],
            parent_id=parent_id,
            description=entry["description"],
            auto_suggested=False,
        )
        db.add(cat)
        await db.flush()
        by_slug[cat.slug] = cat
        created = True

    if created:
        await db.commit()
    return list(by_slug.values())


def classify_topic(title: str, text: str = "") -> str:
    """Classify a topic/document into the hierarchical taxonomy."""
    blob = f" {title} {text} ".lower()
    best_slug = "general-knowledge"
    best_score = 0
    for slug, kws in _CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in kws if kw in blob)
        if score > best_score:
            best_score = score
            best_slug = slug
    return best_slug


async def suggest_category_if_needed(
    db: AsyncSession,
    *,
    topic: str,
    title: str,
    summary: str,
) -> str:
    """Classify into existing taxonomy or auto-suggest a safe subcategory if clearly distinct."""
    await ensure_default_taxonomy(db)
    slug = classify_topic(f"{topic} {title}", summary)
    if slug != "general-knowledge":
        return slug

    # Auto-suggest clean slug for recurring specialized topics if 2+ words
    cleaned = re.sub(r"[^a-z0-9\s-]", "", topic.lower()).strip()
    parts = [p for p in cleaned.split() if len(p) > 2]
    if 1 <= len(parts) <= 3:
        candidate = "-".join(parts)[:60]
        existing = (
            await db.execute(select(KnowledgeCategory).where(KnowledgeCategory.slug == candidate))
        ).scalar_one_or_none()
        if existing:
            return existing.slug
        parent = (
            await db.execute(select(KnowledgeCategory).where(KnowledgeCategory.slug == "general-knowledge"))
        ).scalar_one_or_none()
        new_cat = KnowledgeCategory(
            name=" ".join(p.capitalize() for p in parts),
            slug=candidate,
            parent_id=parent.id if parent else None,
            description=f"Auto-discovered topic category for {topic}",
            auto_suggested=True,
        )
        db.add(new_cat)
        await db.commit()
        return new_cat.slug
    return "general-knowledge"
