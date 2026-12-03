"""Shared pytest fixtures with isolated per-session SQLite test database."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db.session import init_db_engine
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "babloo_test.db"
    monkeypatch.setenv("BABLOO_DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("BABLOO_OLLAMA_ENABLED", "false")
    monkeypatch.setenv("BABLOO_CLOUD_LLM_ENABLED", "false")
    get_settings.cache_clear()
    init_db_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    get_settings.cache_clear()


def pair_device(
    client: TestClient,
    *,
    device_name: str = "Test Desktop",
    platform: str = "windows",
    scopes: list[str] | None = None,
) -> dict:
    """Helper to pair a device and return its device_id and access_token."""
    if scopes is None:
        scopes = [
            "command:execute",
            "device:read",
            "device:manage",
            "memory:read",
            "memory:write",
            "desktop:control",
        ]
    init_resp = client.post(
        "/api/v1/auth/pair/init",
        json={
            "device_name": device_name,
            "platform": platform,
            "requested_scopes": scopes,
        },
    )
    assert init_resp.status_code == 200
    code = init_resp.json()["code"]

    complete_resp = client.post(
        "/api/v1/auth/pair/complete",
        json={"code": code, "capabilities": ["telemetry", "automation"]},
    )
    assert complete_resp.status_code == 200
    return complete_resp.json()
