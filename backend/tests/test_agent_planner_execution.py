"""End-to-end execution tests for Phase 4 multilingual agent planner & tool execution."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.agent import task_state_manager
from app.security.autonomy import update_autonomy_state
from app.ws.manager import ws_manager
from tests.conftest import pair_device


@pytest.fixture(autouse=True)
def reset_state():
    task_state_manager.clear()
    update_autonomy_state(
        mode="trusted_autonomy",
        allow_low_risk_auto=True,
        allow_medium_risk_auto=False,
        allow_high_risk_auto=False,
        trusted_actions=[],
        emergency_halted=False,
    )
    yield
    task_state_manager.clear()


def _setup_devices(client: TestClient) -> tuple[dict[str, str], dict]:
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
    return {"Authorization": f"Bearer {web['access_token']}"}, win


async def _mock_windows_dispatch(device_id, action_name, parameters, timeout_seconds=15.0):
    if action_name == "desktop.app.launch":
        app = parameters.get("app_name")
        if app not in {"youtube", "file explorer", "chrome", "notepad", "calculator"}:
            return {"executed": False, "verified": False, "error": f"Unapproved app: {app}"}
        return {"executed": True, "verified": True, "evidence": {"app_name": app}}
    if action_name == "desktop.youtube.search":
        q = parameters.get("query", "")
        return {
            "executed": True,
            "verified": True,
            "evidence": {
                "query": q,
                "url": f"https://www.youtube.com/results?search_query={q}",
                "top_video_id": "yt_radhima_001",
                "top_video_title": f"{q} - Official",
            },
        }
    if action_name == "desktop.youtube.play":
        vid = parameters.get("video_id", "")
        if not vid:
            return {"executed": False, "verified": False, "error": "Missing video_id"}
        return {
            "executed": True,
            "verified": True,
            "evidence": {"video_id": vid, "url": f"https://www.youtube.com/watch?v={vid}&autoplay=1"},
        }
    if action_name == "desktop.browser.search":
        q = parameters.get("query", "")
        return {
            "executed": True,
            "verified": True,
            "evidence": {"query": q, "summary": f"Results for {q}"},
        }
    return {"executed": False, "verified": False, "error": f"Unsupported {action_name}"}


@pytest.mark.parametrize(
    ("goal", "expected_actions"),
    [
        ("Open YouTube.", ["desktop.app.launch"]),
        ("Open File Explorer.", ["desktop.app.launch"]),
        ("Play Tamil songs on YouTube.", ["desktop.app.launch", "desktop.youtube.search"]),
        (
            "radhima song play in tamil",
            ["desktop.app.launch", "desktop.youtube.search", "desktop.youtube.play"],
        ),
        ("Search YouTube for Tamil melody songs.", ["desktop.app.launch", "desktop.youtube.search"]),
        ("YouTube ah open pannu.", ["desktop.app.launch"]),
        ("Tamil song play pannu.", ["desktop.app.launch", "desktop.youtube.search"]),
        ("Malayalam song play pannu.", ["desktop.app.launch", "desktop.youtube.search"]),
        (
            "Open Chrome and search Python interview questions.",
            ["desktop.app.launch", "desktop.browser.search"],
        ),
    ],
)
def test_multilingual_commands_plan_and_execute_end_to_end(
    client: TestClient, goal: str, expected_actions: list[str]
) -> None:
    headers, win = _setup_devices(client)
    orig = ws_manager.dispatch_and_verify
    mock_dispatch = AsyncMock(side_effect=_mock_windows_dispatch)
    ws_manager.dispatch_and_verify = mock_dispatch  # type: ignore[method-assign]
    try:
        resp = client.post(
            "/api/v1/agent/tasks",
            json={"goal": goal, "target_device_id": win["device_id"]},
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = orig  # type: ignore[method-assign]

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed", f"Goal '{goal}' failed: {data}"
    assert [s["action_name"] for s in data["steps"]] == expected_actions
    assert all(s["status"] == "completed" for s in data["steps"])

    # Verify Open File Explorer emits exact canonical 'file explorer'
    if goal == "Open File Explorer.":
        assert data["steps"][0]["parameters"]["app_name"] == "file explorer"
    # Verify named song interpolated video_id from search into play
    if goal == "radhima song play in tamil":
        play_call = mock_dispatch.call_args_list[2].args[2]
        assert play_call["video_id"] == "yt_radhima_001"


def test_structured_intent_routing_and_zero_step_diagnostics(client: TestClient) -> None:
    from app.agent.planner import classify_intent

    assert classify_intent("Open YouTube.") == "app.launch"
    assert classify_intent("Open File Explorer.") == "file.explorer.open"
    assert classify_intent("Search YouTube for Tamil melody songs.") == "media.search"
    assert classify_intent("radhima song play in tamil") == "media.play"
    assert classify_intent("search Python interview questions") == "browser.search"
    assert classify_intent("Check CPU usage") == "system.control"
    assert classify_intent("Tell me a joke") == "general.conversation"

    headers, win = _setup_devices(client)
    resp = client.post(
        "/api/v1/agent/tasks",
        json={"goal": "Tell me a joke", "target_device_id": win["device_id"]},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "failed"
    assert "general.conversation" in (data["error"] or "")
