"""Automated tests for BABLOO Core, Memory, Health, and WebSocket hub."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.intent import detect_language, plan_command
from tests.conftest import pair_device


def test_health_endpoint_works_without_ollama(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["db"] == "sqlite"
    assert data["providers"]["ollama"]["available"] is False


def test_memory_crud_search_export_delete(client: TestClient) -> None:
    paired = pair_device(client)
    headers = {"Authorization": f"Bearer {paired['access_token']}"}

    # Create
    create_resp = client.post(
        "/api/v1/memory",
        json={
            "key": "preferred_editor",
            "content": "User prefers VS Code for Python projects.",
            "scope": "global",
            "category": "preference",
            "tags": ["ide", "python"],
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    mem_id = create_resp.json()["id"]

    # Search
    search_resp = client.get("/api/v1/memory?q=VS%20Code", headers=headers)
    assert search_resp.status_code == 200
    assert len(search_resp.json()) == 1
    assert search_resp.json()[0]["id"] == mem_id

    # Export
    export_resp = client.post("/api/v1/memory/export", headers=headers)
    assert export_resp.status_code == 200
    assert export_resp.json()["count"] == 1

    # Delete
    del_resp = client.delete(f"/api/v1/memory/{mem_id}", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    # Confirm deleted
    after = client.get("/api/v1/memory?q=VS%20Code", headers=headers).json()
    assert len(after) == 0


def test_multilingual_intent_and_ai_vs_action_distinction(client: TestClient) -> None:
    assert detect_language("Remember my birthday is June 10") == "en"
    assert detect_language("मेरा नाम याद रखो") == "hi"
    assert detect_language("Hola, abrir sistema") == "es"

    plan = plan_command("Remember that I use Windows 11")
    assert plan.intent_type == "memory_write"
    assert plan.action_name == "memory.write"

    paired = pair_device(client)
    headers = {"Authorization": f"Bearer {paired['access_token']}"}

    # Conversational query -> ai_generated, action_executed=False
    chat_resp = client.post(
        "/api/v1/commands",
        json={"text": "Explain what BABLOO is in one sentence."},
        headers=headers,
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["response_type"] == "ai_generated"
    assert chat_data["action_executed"] is False
    assert chat_data["verified"] is False

    # Verified backend memory action -> verified_action, action_executed=True, verified=True
    mem_cmd = client.post(
        "/api/v1/commands",
        json={"text": "Remember that my primary workspace is BABLOO"},
        headers=headers,
    )
    assert mem_cmd.status_code == 200
    mem_data = mem_cmd.json()
    assert mem_data["response_type"] == "verified_action"
    assert mem_data["action_executed"] is True
    assert mem_data["verified"] is True


def test_websocket_auth_heartbeat_and_command(client: TestClient) -> None:
    paired = pair_device(client)
    token = paired["access_token"]

    with client.websocket_connect(f"/ws/v1/connect?token={token}") as ws:
        sync_msg = ws.receive_json()
        assert sync_msg["type"] == "system.state_sync"
        assert sync_msg["payload"]["status"] == "connected"

        ws.send_json({"type": "device.heartbeat", "payload": {"cpu": 12.5}})
        ack = ws.receive_json()
        assert ack["type"] == "device.heartbeat_ack"
        assert ack["payload"]["ok"] is True

        ws.send_json({"type": "command.submit", "payload": {"text": "Remember WebSocket works"}})
        cmd_res = ws.receive_json()
        assert cmd_res["type"] == "command.result"
        assert cmd_res["payload"]["verified"] is True


async def test_provider_status_ollama_settings_reload_and_fallback(
    client: TestClient, monkeypatch
) -> None:
    from unittest.mock import AsyncMock, patch
    from app.config import get_settings
    from app.core.gemini_brain import GeminiQuotaError
    from app.core.providers import get_llm_router

    _ = client
    router = get_llm_router()
    orig_local_id = id(router.local)

    # 1. Ollama disabled -> provider_status reports disabled & unavailable
    monkeypatch.setenv("BABLOO_OLLAMA_ENABLED", "false")
    get_settings.cache_clear()
    status_disabled = await router.provider_status()
    assert status_disabled["ollama"]["enabled"] is False
    assert status_disabled["ollama"]["available"] is False
    assert id(router.local) == orig_local_id  # same instance, no unnecessary re-instantiation

    # 2. Settings changed after router initialization (disabled -> enabled)
    monkeypatch.setenv("BABLOO_OLLAMA_ENABLED", "true")
    monkeypatch.setenv("BABLOO_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    get_settings.cache_clear()
    with patch.object(router.local, "is_available", AsyncMock(return_value=True)), patch(
        "app.core.providers.httpx.AsyncClient.post",
        AsyncMock(return_value=type("R", (), {"status_code": 200, "json": lambda self: {"response": "OK"}})()),
    ):
        status_enabled = await router.provider_status()
        assert status_enabled["ollama"]["enabled"] is True
        assert status_enabled["ollama"]["available"] is True
        assert router.local.generation_verified is True

    # 3. Settings changed back to disabled -> cached generation_verified is invalidated
    monkeypatch.setenv("BABLOO_OLLAMA_ENABLED", "false")
    get_settings.cache_clear()
    status_re_disabled = await router.provider_status()
    assert status_re_disabled["ollama"]["enabled"] is False
    assert status_re_disabled["ollama"]["available"] is False

    # 4. Ollama enabled but unavailable (unreachable port)
    monkeypatch.setenv("BABLOO_OLLAMA_ENABLED", "true")
    monkeypatch.setenv("BABLOO_OLLAMA_BASE_URL", "http://127.0.0.1:59999")
    get_settings.cache_clear()
    status_unavail = await router.provider_status()
    assert status_unavail["ollama"]["enabled"] is True
    assert status_unavail["ollama"]["available"] is False
    assert status_unavail["ollama"]["error"]

    # 5. Gemini quota exhausted -> automatic fallback to Ollama
    router.gemini_cooldown_until = 0.0
    router.state = "GEMINI_AVAILABLE"
    router.local.sync_settings(get_settings())
    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(
            router.gemini,
            "chat",
            AsyncMock(side_effect=GeminiQuotaError("HTTP 429 RESOURCE_EXHAUSTED")),
        ),
        patch.object(router.local, "is_available", AsyncMock(return_value=True)),
        patch.object(
            router.local,
            "chat",
            AsyncMock(
                return_value=type(
                    "R", (), {"text": "Fallback OK", "provider": "ollama", "model": "qwen2.5:3b", "is_fallback": True}
                )()
            ),
        ),
    ):
        resp = await router.generate([{"role": "user", "content": "Hello"}])
        assert resp.provider == "ollama"
        assert resp.is_fallback is True
        assert resp.text == "Fallback OK"

    get_settings.cache_clear()
