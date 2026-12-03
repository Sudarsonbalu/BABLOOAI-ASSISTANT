"""Integration & error-handling tests for Google Gemini AI Brain and Gemini Live Voice."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.core.gemini_brain import (
    GeminiAuthError,
    GeminiNetworkError,
    GeminiProvider,
    GeminiQuotaError,
    classify_gemini_exception,
)
from app.voice.gemini_live import build_live_connect_config, get_gemini_live_status
from tests.conftest import pair_device


def _load_real_env_key() -> str:
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("GEMINI_API_KEY", "").strip()


def test_provider_status_never_exposes_api_key(client: TestClient) -> None:
    real_key = _load_real_env_key()
    resp = client.get("/api/v1/providers/status")
    assert resp.status_code == 200
    raw = resp.text
    if real_key:
        assert real_key not in raw
    body = resp.json()
    assert "gemini" in body
    assert "ollama" in body
    assert "gemini_live" in body


def test_live_websocket_requires_authentication(client: TestClient) -> None:
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/v1/voice/live?token=invalid-jwt"):
            pass


def test_error_classification_for_invalid_key_quota_and_network() -> None:
    assert isinstance(classify_gemini_exception(RuntimeError("API_KEY_INVALID")), GeminiAuthError)
    assert isinstance(classify_gemini_exception(RuntimeError("429 RESOURCE_EXHAUSTED quota")), GeminiQuotaError)
    assert isinstance(classify_gemini_exception(TimeoutError("timed out")), GeminiNetworkError)


@pytest.mark.asyncio
async def test_real_gemini_text_streaming_and_multilingual() -> None:
    real_key = _load_real_env_key()
    if not real_key:
        pytest.skip("GEMINI_API_KEY not set in backend/.env")

    provider = GeminiProvider(Settings(gemini_api_key=real_key, gemini_enabled=True))
    health = await provider.check_health()
    assert health["connected"] is True

    # 1. Text generation
    res = await provider.chat([{"role": "user", "content": "Reply with exactly: BABLOO_GEMINI_READY"}])
    assert "BABLOO_GEMINI_READY" in res["text"]

    # 2. Streaming response
    tokens = []
    async for tok in provider.stream_chat([{"role": "user", "content": "Say hello in Tamil script."}]):
        tokens.append(tok)
    joined = "".join(tokens)
    assert len(joined) > 0

    # 3. Multilingual Tanglish understanding
    tg = await provider.chat(
        [{"role": "user", "content": "Vanakkam Babloo! Epdi irukka? Reply briefly in Tanglish."}]
    )
    assert len(tg["text"]) > 0


@pytest.mark.asyncio
async def test_real_gemini_live_audio_session() -> None:
    real_key = _load_real_env_key()
    if not real_key:
        pytest.skip("GEMINI_API_KEY not set in backend/.env")

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=real_key, http_options={"api_version": "v1alpha"})
    settings = get_settings()
    config = build_live_connect_config()
    audio_bytes_received = 0

    async with client.aio.live.connect(model=settings.gemini_live_model, config=config) as session:
        await session.send_client_content(
            turns=types.Content(
                role="user",
                parts=[types.Part.from_text(text="Say Vanakkam in Tamil.")],
            ),
            turn_complete=True,
        )
        async for response in session.receive():
            sc = getattr(response, "server_content", None)
            if sc is None:
                continue
            mt = getattr(sc, "model_turn", None)
            if mt and getattr(mt, "parts", None):
                for part in mt.parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        audio_bytes_received += len(inline.data)
            if getattr(sc, "turn_complete", False):
                break

    assert audio_bytes_received > 0
    live_status = get_gemini_live_status()
    assert live_status["input_mime_type"] == "audio/pcm;rate=16000"
    assert live_status["output_sample_rate_hz"] == 24000


@pytest.mark.asyncio
async def test_gemini_function_calling_routes_through_babloo_agent(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "desktop:control"],
    )
    win = pair_device(
        client,
        device_name="Windows PC",
        platform="windows",
        scopes=["command:execute", "device:read", "desktop:control"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    from app.ws.manager import ws_manager

    orig = ws_manager.dispatch_and_verify
    ws_manager.dispatch_and_verify = AsyncMock(
        return_value={"executed": True, "verified": True, "evidence": {"app_name": "youtube"}}
    )  # type: ignore[method-assign]
    try:
        with patch(
            "app.core.gemini_brain.GeminiProvider.plan_agent_tools",
            new=AsyncMock(return_value=[{"name": "open_application", "args": {"app_name": "youtube"}}]),
        ):
            resp = client.post(
                "/api/v1/agent/tasks",
                json={"goal": "Open YouTube", "target_device_id": win["device_id"]},
                headers=headers,
            )
    finally:
        ws_manager.dispatch_and_verify = orig  # type: ignore[method-assign]

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["steps"][0]["action_name"] == "desktop.app.launch"
