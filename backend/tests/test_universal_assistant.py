"""Tests for Universal Natural-Language Action Engine & Multilingual STT capabilities."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.desktop_catalog import validate_desktop_target
from app.core.intent import plan_command
from app.main import app
from app.security.permissions import ACTION_ALLOWLIST, RiskLevel
from app.voice.stt import get_stt_capabilities


def test_intent_screenshot_and_volume_and_new_apps() -> None:
    p1 = plan_command("Take a screenshot", default_target_platform="windows")
    assert p1.intent_type == "device_action"
    assert p1.action_name == "desktop.screenshot"
    assert p1.target_platform == "windows"

    p2 = plan_command("Set volume to 55%", default_target_platform="windows")
    assert p2.intent_type == "device_action"
    assert p2.action_name == "desktop.volume.set"
    assert p2.parameters["percent"] == 55

    p3 = plan_command("Pause music", default_target_platform="windows")
    assert p3.intent_type == "device_action"
    assert p3.action_name == "desktop.media.control"
    assert p3.parameters["command"] == "play_pause"

    assert validate_desktop_target("edge") is not None
    assert validate_desktop_target("paint") is not None
    assert validate_desktop_target("terminal") is not None


def test_permissions_allowlist_has_screenshot_and_volume() -> None:
    assert "desktop.screenshot" in ACTION_ALLOWLIST
    assert ACTION_ALLOWLIST["desktop.screenshot"].risk_level == RiskLevel.LOW
    assert ACTION_ALLOWLIST["desktop.screenshot"].requires_confirmation is False

    assert "desktop.volume.set" in ACTION_ALLOWLIST
    assert ACTION_ALLOWLIST["desktop.volume.set"].risk_level == RiskLevel.LOW
    assert ACTION_ALLOWLIST["desktop.volume.set"].requires_confirmation is False


def test_stt_capabilities_exposes_multilingual_fields() -> None:
    caps = get_stt_capabilities()
    assert "faster_whisper_installed" in caps
    assert "gemini_stt_available" in caps
    assert "auto_multilingual_supported" in caps
    assert "tanglish" in caps["supported_languages"]


@pytest.mark.asyncio
async def test_command_routes_compound_goal_to_agent_engine() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        init_resp = await client.post(
            "/api/v1/auth/pair/init",
            json={
                "device_name": "Web HUD",
                "platform": "web",
                "requested_scopes": ["command:execute", "device:read", "desktop:control", "desktop:media"],
            },
        )
        assert init_resp.status_code == 200
        code = init_resp.json()["code"]
        comp_resp = await client.post("/api/v1/auth/pair/complete", json={"code": code, "capabilities": ["web_hud"]})
        assert comp_resp.status_code == 200
        token = comp_resp.json()["access_token"]

        # Compound / agent-style command should plan into autonomous_agent_task (not plain chat)
        cmd_resp = await client.post(
            "/api/v1/commands",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": "Create folder BablooNotes"},
        )
        assert cmd_resp.status_code == 200
        data = cmd_resp.json()
        assert data["plan"]["intent_type"] == "autonomous_agent_task"
        assert len(data["plan"]["steps"]) >= 1
        assert data["plan"]["steps"][0]["action_name"] == "desktop.folder.create"
