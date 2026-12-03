"""Milestone 9 E2E tests: Real Live Information APIs, idempotency, and Ollama fallback integration."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.gemini_brain import GeminiQuotaError
from app.core.live_info import LiveInfoRegistry, get_live_info_registry
from app.core.providers import get_llm_router
from app.main import app


@pytest.mark.asyncio
async def test_real_live_weather_currency_time_and_news() -> None:
    reg = get_live_info_registry()

    w = await reg.get_weather("Chennai", include_tomorrow=True)
    assert w.success is True, f"Weather failed: {w.error}"
    assert w.verified is True
    assert "open-meteo.com" in w.source
    assert "Chennai" in w.data["location"]

    fx = await reg.convert_currency(100.0, "USD", "INR")
    assert fx.success is True, f"Currency failed: {fx.error}"
    assert fx.data["converted"] > 0
    assert fx.data["date"]
    assert "frankfurter" in fx.source

    tm = await reg.get_world_time("Tokyo")
    assert tm.success is True
    assert tm.data["timezone"] == "Asia/Tokyo"

    nw = await reg.search_web_or_news("Python programming", news_mode=True)
    assert nw.success is True, f"News failed: {nw.error}"
    assert len(nw.data.get("items", [])) >= 1


@pytest.mark.asyncio
async def test_live_api_down_returns_honest_error() -> None:
    reg = LiveInfoRegistry()
    with patch.object(reg, "_fetch_json", AsyncMock(side_effect=TimeoutError("Upstream timed out"))):
        res = await reg.get_weather("Chennai")
        assert res.success is False
        assert res.verified is False
        assert "timed out" in (res.error or "").lower()


@pytest.mark.asyncio
async def test_command_idempotency_and_live_info_during_ollama_fallback() -> None:
    router = get_llm_router()
    router.gemini_cooldown_until = 0.0
    router.state = "GEMINI_AVAILABLE"
    gemini_429 = GeminiQuotaError("HTTP 429 RESOURCE_EXHAUSTED")

    with (
        patch.object(router.gemini, "is_available", AsyncMock(return_value=True)),
        patch.object(router.gemini, "chat", AsyncMock(side_effect=gemini_429)),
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

            # Idempotency: same request_id returns exact same command_id without re-executing
            r1 = await client.post(
                "/api/v1/commands",
                headers=headers,
                json={"text": "100 USD to INR", "request_id": "req_idem_001"},
            )
            r2 = await client.post(
                "/api/v1/commands",
                headers=headers,
                json={"text": "100 USD to INR", "request_id": "req_idem_001"},
            )
            assert r1.status_code == 200 and r2.status_code == 200
            assert r1.json()["command_id"] == r2.json()["command_id"]
            assert r1.json()["verified"] is True
            assert "frankfurter" in r1.json()["provider"]

            # Health endpoint reports real verified Ollama generation
            health_resp = await client.get("/api/v1/health")
            assert health_resp.status_code == 200
            h = health_resp.json()["providers"]
            assert "ollama" in h
