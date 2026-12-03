"""End-to-end tests for guaranteed automatic Gemini -> Ollama (qwen2.5:3b) failover & recovery."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.agent.planner import plan_agent_task_with_gemini
from app.core.gemini_brain import GeminiQuotaError
from app.core.providers import LLMRouter, get_llm_router
from app.main import app


@pytest.mark.asyncio
async def test_real_ollama_failover_on_gemini_429_and_recovery() -> None:
    router = LLMRouter(
        quota_cooldown_seconds=5.0,
        rate_limit_cooldown_seconds=5.0,
        recovery_probe_interval_seconds=0.0,
    )
    if not await router.local.is_available():
        pytest.skip("Local Ollama qwen2.5:3b is not running on 127.0.0.1:11434")

    gemini_429 = GeminiQuotaError("Gemini API quota exhausted (HTTP 429 / RESOURCE_EXHAUSTED).")
    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(router.gemini, "chat", AsyncMock(side_effect=gemini_429)) as mock_gemini_chat,
    ):
        # 1-3: Gemini 429 triggers automatic failover to real local Ollama qwen2.5:3b
        res1 = await router.generate(
            [
                {"role": "system", "content": "Reply concisely in English."},
                {"role": "user", "content": "Say hello in 3 words."},
            ]
        )
        assert res1.provider == "ollama"
        assert res1.model == "qwen2.5:3b"
        assert res1.is_fallback is True
        assert len(res1.text.strip()) > 0
        assert router.state == "OLLAMA_ACTIVE"
        assert router.active_provider == "ollama"
        assert mock_gemini_chat.call_count == 1

        # 9: During cooldown, Gemini is NOT retried repeatedly
        res2 = await router.generate([{"role": "user", "content": "Reply with OK."}])
        assert res2.provider == "ollama"
        assert mock_gemini_chat.call_count == 1

    # 8: Recovery does not interrupt active Ollama request
    router.active_ollama_requests = 1
    assert await router._maybe_recover_gemini() is False
    router.active_ollama_requests = 0

    # Simulate cooldown expiry and Gemini recovery
    import time

    router.gemini_cooldown_until = time.monotonic() - 1.0
    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(
            router.gemini,
            "chat",
            AsyncMock(
                return_value=type(
                    "R", (), {"text": "Recovered Gemini response.", "provider": "gemini", "model": "gemini-2.5-flash", "is_fallback": False}
                )()
            ),
        ),
    ):
        res3 = await router.generate([{"role": "user", "content": "Hello"}])
        assert res3.provider == "gemini"
        assert res3.is_fallback is False
        assert router.state == "GEMINI_AVAILABLE"


@pytest.mark.asyncio
async def test_chat_voice_stream_reasoning_and_agent_failover_with_real_ollama() -> None:
    router = get_llm_router()
    if not await router.local.is_available():
        pytest.skip("Local Ollama qwen2.5:3b is not running on 127.0.0.1:11434")

    # Reset router state for test isolation
    router.gemini_cooldown_until = 0.0
    router.state = "GEMINI_AVAILABLE"
    gemini_429 = GeminiQuotaError("HTTP 429 RESOURCE_EXHAUSTED")

    async def failing_stream(*_args, **_kwargs):
        raise gemini_429
        yield ""  # pragma: no cover

    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(router.gemini, "chat", AsyncMock(side_effect=gemini_429)),
        patch.object(router.gemini, "stream_chat", failing_stream),
        patch.object(router.gemini._gemini, "plan_agent_tools", AsyncMock(side_effect=gemini_429)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            init_resp = await client.post(
                "/api/v1/auth/pair/init",
                json={
                    "device_name": "Web HUD",
                    "platform": "web",
                    "requested_scopes": ["command:execute", "device:read", "desktop:control"],
                },
            )
            code = init_resp.json()["code"]
            comp_resp = await client.post("/api/v1/auth/pair/complete", json={"code": code, "capabilities": ["web_hud"]})
            token = comp_resp.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            # 4: Chat Mode failover
            chat_resp = await client.post(
                "/api/v1/commands",
                headers=headers,
                json={"text": "Explain how photosynthesis works in one short sentence."},
            )
            assert chat_resp.status_code == 200
            chat_data = chat_resp.json()
            assert chat_data["provider"] == "ollama"
            assert chat_data["model"] == "qwen2.5:3b"
            assert len(chat_data["reply_text"].strip()) > 0

            # 5: Voice / Streaming Mode failover
            stream_resp = await client.post(
                "/api/v1/commands/stream",
                headers=headers,
                json={"text": "Say vanakkam briefly."},
            )
            assert stream_resp.status_code == 200
            assert '"provider": "ollama"' in stream_resp.text
            assert '"model": "qwen2.5:3b"' in stream_resp.text

            # 6: Reasoning Engine failover
            reason_resp = await client.post(
                "/api/v1/reasoning/analyze",
                headers=headers,
                json={"query": "Compare Python vs FastAPI briefly."},
            )
            assert reason_resp.status_code == 200
            assert len(reason_resp.json()["user_reply"].strip()) > 0

            # 7: Deterministic Windows command still works without needing any LLM
            det_resp = await client.post(
                "/api/v1/commands",
                headers=headers,
                json={"text": "Open Notepad"},
            )
            assert det_resp.status_code == 200
            det_data = det_resp.json()
            assert det_data["provider"] is None
            assert "notepad" in det_data["reply_text"].lower() or "windows" in det_data["reply_text"].lower()

        # 7b: Autonomous Agent planner failover to Ollama
        _lang, _steps = await plan_agent_task_with_gemini("Please open notepad for me")
        assert len(_steps) >= 1


@pytest.mark.asyncio
async def test_honest_error_when_both_gemini_and_ollama_unavailable() -> None:
    router = LLMRouter()
    gemini_429 = GeminiQuotaError("HTTP 429 RESOURCE_EXHAUSTED")
    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(router.gemini, "chat", AsyncMock(side_effect=gemini_429)),
        patch.object(router.local, "is_available", AsyncMock(return_value=False)),
    ):
        router.local.last_error = "Ollama is running, but model 'qwen2.5:3b' is missing. Install it with: ollama pull qwen2.5:3b"
        res = await router.generate([{"role": "user", "content": "Hello"}])
        assert res.provider == "none"
        assert res.model == "offline"
        assert router.state == "OLLAMA_UNAVAILABLE"
        assert "ollama pull qwen2.5:3b" in res.text
