"""Automated tests for AI-to-Windows execution integration (mocked Windows execution)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.core.desktop_catalog import validate_desktop_target
from app.core.intent import plan_command
from app.ws.manager import ws_manager
from tests.conftest import pair_device


def test_intent_detection_youtube_and_calculator() -> None:
    p_yt = plan_command("Open YouTube.", default_target_platform="web")
    assert p_yt.intent_type == "device_action"
    assert p_yt.action_name == "desktop.app.launch"
    assert p_yt.target_platform == "windows"
    assert p_yt.parameters["app_name"] == "youtube"

    p_calc = plan_command("Can you open Calculator?", default_target_platform="web")
    assert p_calc.action_name == "desktop.app.launch"
    assert p_calc.target_platform == "windows"
    assert p_calc.parameters["app_name"] == "calculator"

    p_tamil = plan_command("YouTube open pannu", default_target_platform="web")
    assert p_tamil.action_name == "desktop.app.launch"
    assert p_tamil.parameters["app_name"] == "youtube"


def test_desktop_allowlist_validation() -> None:
    yt = validate_desktop_target("youtube")
    assert yt is not None
    assert yt.target == "https://www.youtube.com"
    assert yt.kind == "url"

    calc = validate_desktop_target("calculator")
    assert calc is not None
    assert calc.target == "calc.exe"

    assert validate_desktop_target("powershell -enc bad") is None
    assert validate_desktop_target("unknown_malware") is None


def test_invalid_app_and_missing_permission_rejected(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}
    client.put("/api/v1/security/autonomy", json={"mode": "supervised"}, headers=headers)

    # Unapproved app rejected before confirmation
    bad = client.post("/api/v1/commands", json={"text": "Open EvilBinary"}, headers=headers)
    assert bad.status_code == 200
    assert bad.json()["status"] == "denied"
    assert bad.json()["response_type"] == "security_denied"
    assert bad.json()["requires_confirmation"] is False

    # Missing desktop:control permission rejected
    restricted = pair_device(
        client,
        device_name="Restricted Web",
        platform="web",
        scopes=["command:execute", "device:read"],
    )
    r_headers = {"Authorization": f"Bearer {restricted['access_token']}"}
    denied = client.post("/api/v1/commands", json={"text": "Open YouTube"}, headers=r_headers)
    assert denied.status_code == 200
    assert denied.json()["status"] == "denied"


def test_open_youtube_confirmation_approve_and_offline_no_false_success(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control"],
    )
    win = pair_device(
        client,
        device_name="Windows PC",
        platform="windows",
        scopes=["command:execute", "device:read", "desktop:control"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}
    client.put("/api/v1/security/autonomy", json={"mode": "supervised"}, headers=headers)

    # 1. Submit "Open YouTube" -> creates confirmation targeting Windows PC
    cmd = client.post("/api/v1/commands", json={"text": "Open YouTube"}, headers=headers)
    assert cmd.status_code == 200
    data = cmd.json()
    assert data["status"] == "awaiting_confirmation"
    assert data["requires_confirmation"] is True
    assert data["reply_text"] == "Opening YouTube requires your approval."
    assert data["plan"]["action_name"] == "desktop.app.launch"
    assert data["plan"]["parameters"]["target"] == "https://www.youtube.com"
    conf_id = data["confirmation_id"]

    # 2. Approve while Windows agent is OFFLINE -> must NOT pretend it succeeded
    res_offline = client.post(
        f"/api/v1/confirmations/{conf_id}/resolve",
        json={"decision": "approve"},
        headers=headers,
    )
    assert res_offline.status_code == 200
    exec_off = res_offline.json()["execution"]
    assert exec_off["verified"] is False
    assert exec_off["action_executed"] is False
    assert "Windows agent is offline" in exec_off["reply_text"]

    # 3. Verify audit log recorded the failed attempt
    audits = client.get("/api/v1/audit", headers=headers).json()
    assert any(a["event_type"] == "confirmation.created" for a in audits)
    assert any(a["event_type"] == "confirmation.resolved" for a in audits)
    assert any(a["event_type"] == "action.executed" and a["outcome"] == "failed" for a in audits)

    # 4. Now test approved execution with mocked online Windows agent
    cmd2 = client.post("/api/v1/commands", json={"text": "Open YouTube"}, headers=headers)
    conf2_id = cmd2.json()["confirmation_id"]

    with client.websocket_connect(f"/ws/v1/connect?token={win['access_token']}") as _win_ws:
        health = client.get("/api/v1/health").json()
        assert health["windows_agent_online"] is True

        # Mock dispatch_and_verify to simulate Windows agent returning verified result
        orig_dispatch = ws_manager.dispatch_and_verify
        ws_manager.dispatch_and_verify = AsyncMock(
            return_value={
                "executed": True,
                "verified": True,
                "message": "YouTube opened successfully.",
                "evidence": {"target": "https://www.youtube.com"},
            }
        )
        try:
            res_ok = client.post(
                f"/api/v1/confirmations/{conf2_id}/resolve",
                json={"decision": "approve"},
                headers=headers,
            )
            assert res_ok.status_code == 200
            body = res_ok.json()
            assert body["status"] == "executed"
            assert body["execution"]["verified"] is True
            assert body["execution"]["reply_text"] == "YouTube opened successfully."
        finally:
            ws_manager.dispatch_and_verify = orig_dispatch


async def test_ws_action_result_acknowledgment_and_timeout() -> None:
    class FakeWS:
        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def accept(self) -> None:
            return None

        async def send_json(self, data: dict) -> None:
            self.sent.append(data)

    fake_ws = FakeWS()
    await ws_manager.connect("win_test_1", fake_ws)  # type: ignore[arg-type]
    try:
        # 1. Timeout when agent never replies
        timeout_res = await ws_manager.dispatch_and_verify(
            "win_test_1",
            "desktop.app.launch",
            {"app_name": "youtube"},
            timeout_seconds=0.05,
        )
        assert timeout_res["verified"] is False
        assert "Timed out" in timeout_res["message"]

        # 2. Acknowledgment when agent replies with action.result
        async def dispatch_task():
            return await ws_manager.dispatch_and_verify(
                "win_test_1",
                "desktop.app.launch",
                {"app_name": "youtube"},
                timeout_seconds=1.0,
            )

        task = asyncio.create_task(dispatch_task())
        await asyncio.sleep(0.02)
        sent_action_id = fake_ws.sent[-1]["payload"]["action_id"]
        ws_manager.resolve_action_result(
            sent_action_id,
            {"executed": True, "verified": True, "message": "YouTube opened successfully."},
        )
        ack_res = await task
        assert ack_res["verified"] is True
        assert ack_res["message"] == "YouTube opened successfully."
    finally:
        ws_manager.disconnect("win_test_1")
