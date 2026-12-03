"""BABLOO FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.files import files_alias_router, files_v1_router
from app.api.v1.knowledge import knowledge_router
from app.api.v1.reasoning import reasoning_router
from app.api.v1.routers import router as v1_router
from app.api.v1.routers import ws_router
from app.config import get_settings
from app.db.base import Base
from app.db.models import entities  # noqa: F401 - ensure all ORM models are registered
from app.db.session import get_engine, get_session_factory
from app.knowledge.indexer import ensure_fts_table
from app.knowledge.scheduler import knowledge_scheduler
from app.knowledge.taxonomy import ensure_default_taxonomy


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables, knowledge taxonomy/FTS5, and background scheduler."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = get_session_factory()
    async with factory() as db:
        await ensure_default_taxonomy(db)
        await ensure_fts_table(db)
    settings = get_settings()
    if settings.env != "test":
        from app.security.autonomy import load_autonomy_state

        load_autonomy_state()
    if settings.env != "test" and settings.knowledge_scheduler_enabled:
        knowledge_scheduler.start()
    yield
    await knowledge_scheduler.stop()
    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the BABLOO FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="BABLOO Personal AI OS Backend",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(v1_router)
    app.include_router(knowledge_router)
    app.include_router(reasoning_router)
    app.include_router(files_v1_router)
    app.include_router(files_alias_router)
    app.include_router(ws_router)

    @app.get("/", tags=["root"])
    async def root() -> dict[str, object]:
        return {
            "name": "BABLOO Personal AI OS",
            "version": __version__,
            "status": "online",
            "endpoints": {
                "health": "/api/v1/health",
                "docs": "/docs",
                "redoc": "/redoc",
                "websocket": "/ws/v1/connect",
            },
        }

    return app


app = create_app()
