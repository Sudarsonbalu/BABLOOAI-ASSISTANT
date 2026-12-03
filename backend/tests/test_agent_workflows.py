"""Automated tests for BABLOO Phase 4 Autonomous AI Agent."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.agent import plan_agent_task, task_state_manager
from app.security.autonomy import update_autonomy_state
from app.ws.manager import ws_manager
from tests.conftest import pair_device


@pytest.fixture(autouse=True)
def reset_agent_and_autonomy():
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
    update_autonomy_state(
        mode="trusted_autonomy",
        allow_low_risk_auto=True,
        allow_medium_risk_auto=False,
        allow_high_risk_auto=False,
        trusted_actions=[],
        emergency_halted=False,
    )


def _pair_web_and_windows(client: TestClient) -> tuple[dict[str, str], dict]:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control", "desktop:admin", "memory:read", "memory:write"],
    )
    win = pair_device(
        client,
        device_name="Windows PC",
        platform="windows",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control", "desktop:admin"],
    )
    return {"Authorization": f"Bearer {web['access_token']}"}, win


def test_simple_app_launch_workflow(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)
    mock_dispatch = AsyncMock(
        return_value={
            "executed": True,
            "verified": True,
            "evidence": {"app_name": "notepad", "pid": 1234},
        }
    )
    original = ws_manager.dispatch_and_verify
    ws_manager.dispatch_and_verify = mock_dispatch  # type: ignore[method-assign]
    try:
        resp = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "Open Notepad", "target_device_id": win["device_id"]},
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = original  # type: ignore[method-assign]

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert len(data["steps"]) == 1
    assert data["steps"][0]["action_name"] == "desktop.app.launch"
    assert data["steps"][0]["status"] == "completed"


def test_multistep_chrome_search_and_save_document(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)
    client.put(
        "/api/v1/security/autonomy",
        json={"mode": "trusted_autonomy", "allow_medium_risk_auto": True},
        headers=headers,
    )

    async def fake_dispatch(device_id, action_name, parameters, timeout_seconds=15.0):
        if action_name == "desktop.app.launch":
            return {"executed": True, "verified": True, "evidence": {"app": parameters["app_name"]}}
        if action_name == "desktop.browser.search":
            return {
                "executed": True,
                "verified": True,
                "evidence": {
                    "summary": "Top Python interview questions cover decorators, generators, and GIL.",
                    "url": "https://duckduckgo.com/?q=Python+interview+questions",
                },
            }
        if action_name == "desktop.file.modify":
            return {
                "executed": True,
                "verified": True,
                "evidence": {"path": parameters["path"], "bytes": len(parameters["content"])},
            }
        return {"executed": False, "verified": False, "error": "Unexpected action"}

    original = ws_manager.dispatch_and_verify
    mock_dispatch = AsyncMock(side_effect=fake_dispatch)
    ws_manager.dispatch_and_verify = mock_dispatch  # type: ignore[method-assign]
    try:
        resp = client.post(
            "/api/v1/agent/tasks",
            json={
                "goal": "Open Chrome, search for Python interview questions and save useful results in a document.",
                "target_device_id": win["device_id"],
            },
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = original  # type: ignore[method-assign]

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert [s["action_name"] for s in data["steps"]] == [
        "desktop.app.launch",
        "desktop.browser.search",
        "desktop.file.modify",
    ]
    assert all(s["status"] == "completed" for s in data["steps"])
    # Verify search summary was interpolated into the saved document
    create_call_params = mock_dispatch.call_args_list[2].args[2]
    assert "decorators, generators, and GIL" in create_call_params["content"]


def test_multilingual_planning_tamil_tanglish_and_indic() -> None:
    lang_ta, steps_ta = plan_agent_task("Notepad திற")
    assert lang_ta == "ta-IN"
    assert steps_ta and steps_ta[0].action_name == "desktop.app.launch"

    lang_tg, steps_tg = plan_agent_task("Chrome open pannu")
    assert lang_tg == "tanglish"
    assert steps_tg and steps_tg[0].action_name == "desktop.app.launch"

    lang_ml, steps_ml = plan_agent_task("Chrome തുറക്കുക")
    assert lang_ml == "ml-IN"
    assert steps_ml and steps_ml[0].action_name == "desktop.app.launch"


def test_file_creation_and_permission_restriction(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)
    client.put(
        "/api/v1/security/autonomy",
        json={"mode": "trusted_autonomy", "allow_medium_risk_auto": True},
        headers=headers,
    )
    original = ws_manager.dispatch_and_verify
    ws_manager.dispatch_and_verify = AsyncMock(
        return_value={"executed": True, "verified": True, "evidence": {"path": "Documents/notes.txt"}}
    )  # type: ignore[method-assign]
    try:
        create_resp = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "create file notes.txt", "target_device_id": win["device_id"]},
            headers=headers,
        )
        assert create_resp.status_code == 200
        assert create_resp.json()["status"] == "completed"

        # High-risk delete file must pause for confirmation under trusted_autonomy
        del_resp = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "delete file secret.txt", "target_device_id": win["device_id"]},
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = original  # type: ignore[method-assign]

    assert del_resp.status_code == 200
    del_data = del_resp.json()
    assert del_data["status"] == "awaiting_confirmation"
    assert del_data["steps"][0]["status"] == "awaiting_confirmation"
    assert del_data["steps"][0]["confirmation_id"] is not None


def test_transient_failure_recovery_retries_once(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)
    mock_dispatch = AsyncMock(
        side_effect=[
            {"executed": False, "verified": False, "status": "timeout", "error": "Action timed out"},
            {"executed": True, "verified": True, "evidence": {"app": "calculator"}},
        ]
    )
    original = ws_manager.dispatch_and_verify
    ws_manager.dispatch_and_verify = mock_dispatch  # type: ignore[method-assign]
    try:
        resp = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "Open Calculator", "target_device_id": win["device_id"]},
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = original  # type: ignore[method-assign]

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["steps"][0]["attempts"] == 2


def test_duplicate_command_prevention(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)
    mock_dispatch = AsyncMock(
        return_value={"executed": True, "verified": True, "evidence": {"app": "notepad"}}
    )
    original = ws_manager.dispatch_and_verify
    ws_manager.dispatch_and_verify = mock_dispatch  # type: ignore[method-assign]
    try:
        first = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "Open Notepad", "target_device_id": win["device_id"]},
            headers=headers,
        )
        second = client.post(
            "/api/v1/agent/tasks",
            json={"goal": "  open   notepad ", "target_device_id": win["device_id"]},
            headers=headers,
        )
    finally:
        ws_manager.dispatch_and_verify = original  # type: ignore[method-assign]

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["task_id"] == first.json()["task_id"]
    assert second.json()["duplicate_prevented"] is True
    assert mock_dispatch.call_count == 1


def test_emergency_stop_and_task_stop_endpoint(client: TestClient) -> None:
    headers, win = _pair_web_and_windows(client)

    # 1. Plan without executing, then stop via /stop endpoint
    planned = client.post(
        "/api/v1/agent/tasks",
        json={"goal": "Open Notepad", "target_device_id": win["device_id"], "execute": False},
        headers=headers,
    )
    assert planned.status_code == 200
    task_id = planned.json()["task_id"]

    stopped = client.post(f"/api/v1/agent/tasks/{task_id}/stop", headers=headers)
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
    assert stopped.json()["steps"][0]["status"] == "cancelled"

    # 2. Global emergency halt blocks agent execution
    halt_resp = client.post("/api/v1/security/emergency-stop", headers=headers)
    assert halt_resp.status_code == 200
    blocked = client.post(
        "/api/v1/agent/tasks",
        json={"goal": "Open Calculator", "target_device_id": win["device_id"]},
        headers=headers,
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "failed"
    assert "Emergency halt" in (blocked.json()["error"] or "")
