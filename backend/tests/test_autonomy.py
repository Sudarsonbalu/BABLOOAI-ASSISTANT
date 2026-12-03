"""Automated tests for Configurable Autonomy Modes & Low/Medium/High/Critical risk categories."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.security.autonomy import update_autonomy_state
from app.ws.manager import ws_manager
from tests.conftest import pair_device


@pytest.fixture(autouse=True)
def reset_autonomy_after_test():
    update_autonomy_state(
        mode="trusted_autonomy",
        allow_low_risk_auto=True,
        allow_medium_risk_auto=False,
        allow_high_risk_auto=False,
        trusted_actions=[],
        emergency_halted=False,
    )
    yield
    update_autonomy_state(
        mode="trusted_autonomy",
        allow_low_risk_auto=True,
        allow_medium_risk_auto=False,
        allow_high_risk_auto=False,
        trusted_actions=[],
        emergency_halted=False,
    )


def test_low_risk_executes_immediately_without_confirmation(client: TestClient) -> None:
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

    with client.websocket_connect(f"/ws/v1/connect?token={win['access_token']}") as _win_ws:
        orig_dispatch = ws_manager.dispatch_and_verify
        ws_manager.dispatch_and_verify = AsyncMock(
            return_value={
                "executed": True,
                "verified": True,
                "message": "YouTube opened successfully.",
            }
        )
        try:
            resp = client.post("/api/v1/commands", json={"text": "Open YouTube"}, headers=headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "completed"
            assert data["requires_confirmation"] is False
            assert data["verified"] is True
            assert data["reply_text"] == "YouTube opened successfully."
        finally:
            ws_manager.dispatch_and_verify = orig_dispatch


def test_medium_risk_respects_autonomy_mode(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control", "desktop:admin"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    # 1. Default trusted_autonomy with allow_medium_risk_auto=False -> requires confirmation
    r1 = client.post("/api/v1/commands", json={"text": "Create file notes.txt"}, headers=headers).json()
    assert r1["status"] == "awaiting_confirmation"
    assert r1["requires_confirmation"] is True

    # 2. Switch to Full Autonomy via API -> medium risk executes immediately
    put_resp = client.put(
        "/api/v1/security/autonomy",
        json={"mode": "full_autonomy"},
        headers=headers,
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["mode"] == "full_autonomy"
    assert put_resp.json()["allow_medium_risk_auto"] is True

    win = pair_device(client, device_name="Win", platform="windows", scopes=["command:execute", "desktop:control"])
    with client.websocket_connect(f"/ws/v1/connect?token={win['access_token']}") as _win_ws:
        orig_dispatch = ws_manager.dispatch_and_verify
        ws_manager.dispatch_and_verify = AsyncMock(
            return_value={"executed": True, "verified": True, "message": "File 'notes.txt' saved."}
        )
        try:
            r2 = client.post("/api/v1/commands", json={"text": "Create file notes.txt"}, headers=headers).json()
            assert r2["status"] == "completed"
            assert r2["requires_confirmation"] is False
            assert r2["verified"] is True
        finally:
            ws_manager.dispatch_and_verify = orig_dispatch


def test_high_risk_irreversible_and_financial_always_require_confirmation(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "desktop:control", "desktop:admin"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    # Even in Full Autonomy with all trusted_actions, irreversible & financial actions MUST ask confirmation
    client.put(
        "/api/v1/security/autonomy",
        json={
            "mode": "full_autonomy",
            "allow_high_risk_auto": True,
            "trusted_actions": ["desktop.file.delete", "finance.transaction", "desktop.powershell.run"],
        },
        headers=headers,
    )

    r_del = client.post("/api/v1/commands", json={"text": "Delete file secret.txt"}, headers=headers).json()
    assert r_del["status"] == "awaiting_confirmation"
    assert r_del["requires_confirmation"] is True

    r_fin = client.post("/api/v1/commands", json={"text": "Pay 500 to vendor"}, headers=headers).json()
    assert r_fin["status"] == "awaiting_confirmation"
    assert r_fin["requires_confirmation"] is True

    # Emergency Stop blocks all execution immediately
    stop = client.post("/api/v1/security/emergency-stop", headers=headers).json()
    assert stop["emergency_halted"] is True

    halted = client.post("/api/v1/commands", json={"text": "Open YouTube"}, headers=headers).json()
    assert halted["status"] == "denied"
    assert halted["response_type"] == "security_denied"
    assert "Emergency Stop" in halted["reply_text"]

    # Resume clears the halt
    resumed = client.post("/api/v1/security/emergency-resume", headers=headers).json()
    assert resumed["emergency_halted"] is False


def test_no_prompt_mode_persistence_and_safeguards(client: TestClient, tmp_path) -> None:
    from app.security.autonomy import load_autonomy_state, save_autonomy_state, update_autonomy_state

    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=[
            "command:execute",
            "device:read",
            "device:manage",
            "desktop:control",
            "desktop:admin",
        ],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    # Enable No-Prompt Mode via API
    put_resp = client.put(
        "/api/v1/security/autonomy",
        json={"no_prompt_mode": True},
        headers=headers,
    )
    assert put_resp.status_code == 200
    body = put_resp.json()
    assert body["no_prompt_mode"] is True
    assert body["mode"] == "full_autonomy"
    assert body["allow_low_risk_auto"] is True
    assert body["allow_medium_risk_auto"] is True
    assert body["allow_high_risk_auto"] is True

    # Persist to disk and reload after simulated reset
    policy_file = tmp_path / "autonomy_policy.json"
    save_autonomy_state(policy_file)
    update_autonomy_state(mode="supervised", persist=False)
    assert client.get("/api/v1/security/autonomy", headers=headers).json()["no_prompt_mode"] is False

    load_autonomy_state(policy_file)
    assert client.get("/api/v1/security/autonomy", headers=headers).json()["no_prompt_mode"] is True

    # Medium-risk & non-irreversible actions execute without confirmation prompts when Windows agent is online
    win = pair_device(client, device_name="Win", platform="windows", scopes=["command:execute", "desktop:control"])
    with client.websocket_connect(f"/ws/v1/connect?token={win['access_token']}") as _win_ws:
        orig_dispatch = ws_manager.dispatch_and_verify
        ws_manager.dispatch_and_verify = AsyncMock(
            return_value={"executed": True, "verified": True, "message": "File 'auto.txt' saved."}
        )
        try:
            r_mod = client.post("/api/v1/commands", json={"text": "Create file auto.txt"}, headers=headers).json()
            assert r_mod["status"] == "completed"
            assert r_mod["requires_confirmation"] is False
            assert r_mod["verified"] is True
        finally:
            ws_manager.dispatch_and_verify = orig_dispatch

    # Irreversible and financial safeguards MUST still require confirmation even in No-Prompt Mode
    r_del = client.post("/api/v1/commands", json={"text": "Delete file important.txt"}, headers=headers).json()
    assert r_del["status"] == "awaiting_confirmation"
    assert r_del["requires_confirmation"] is True

    r_fin = client.post("/api/v1/commands", json={"text": "Pay 250 to vendor"}, headers=headers).json()
    assert r_fin["status"] == "awaiting_confirmation"
    assert r_fin["requires_confirmation"] is True
