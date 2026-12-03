"""Automated tests for BABLOO Security (auth, allowlist, confirmations, audit, vault)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.session import get_session_factory
from app.security.permissions import check_permission
from app.security.vault import delete_secret, get_secret, store_secret
from tests.conftest import pair_device


def test_unauthenticated_endpoints_rejected(client: TestClient) -> None:
    assert client.get("/api/v1/devices").status_code == 401
    assert client.post("/api/v1/commands", json={"text": "hello"}).status_code == 401
    assert client.get("/api/v1/memory").status_code == 401


def test_allowlist_and_permission_enforcement() -> None:
    # Unknown action is denied by default
    allowed, _, _ = check_permission(["*"], "shell.exec.arbitrary", "windows")
    assert allowed is False

    # Missing scope is denied
    allowed, reason, _ = check_permission(["device:read"], "desktop.app.launch", "windows")
    assert allowed is False
    assert "Missing required scope" in reason

    # Wrong platform is denied
    allowed, reason, _ = check_permission(["desktop:control"], "desktop.app.launch", "android")
    assert allowed is False
    assert "not permitted on platform" in reason

    # Valid scope + platform is allowed (desktop.app.launch is Low Risk)
    allowed, _, policy = check_permission(["desktop:control"], "desktop.app.launch", "windows")
    assert allowed is True
    assert policy is not None and policy.requires_confirmation is False

    # High-risk irreversible action always requires confirmation
    allowed_del, _, del_policy = check_permission(["desktop:admin"], "desktop.file.delete", "windows")
    assert allowed_del is True
    assert del_policy is not None and del_policy.requires_confirmation is True


def test_command_permission_denied_and_audited(client: TestClient) -> None:
    # Pair a device WITHOUT desktop:control scope
    paired = pair_device(client, scopes=["command:execute", "device:read"])
    headers = {"Authorization": f"Bearer {paired['access_token']}"}

    resp = client.post("/api/v1/commands", json={"text": "open notepad"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "denied"
    assert data["response_type"] == "security_denied"
    assert data["action_executed"] is False
    assert data["verified"] is False

    audit_resp = client.get("/api/v1/audit", headers=headers)
    assert audit_resp.status_code == 200
    events = [e["event_type"] for e in audit_resp.json()]
    assert "command.denied" in events


def test_confirmation_gate_blocks_until_resolved(client: TestClient) -> None:
    paired = pair_device(client)
    headers = {"Authorization": f"Bearer {paired['access_token']}"}
    client.put("/api/v1/security/autonomy", json={"mode": "supervised"}, headers=headers)

    # Medium-risk action must stop at confirmation gate
    resp = client.post("/api/v1/commands", json={"text": "open notepad"}, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "awaiting_confirmation"
    assert data["requires_confirmation"] is True
    assert data["action_executed"] is False
    assert data["verified"] is False
    conf_id = data["confirmation_id"]
    assert conf_id is not None

    # Pending list contains it
    pending = client.get("/api/v1/confirmations/pending", headers=headers).json()
    assert any(p["id"] == conf_id for p in pending)

    # Deny confirmation
    resolve = client.post(
        f"/api/v1/confirmations/{conf_id}/resolve",
        json={"decision": "deny", "reason": "User cancelled"},
        headers=headers,
    )
    assert resolve.status_code == 200
    assert resolve.json()["status"] == "denied"
    assert resolve.json()["action_executed"] is False


async def test_encrypted_credential_vault(client: TestClient) -> None:
    _ = client  # ensures isolated test DB is initialized
    factory = get_session_factory()
    async with factory() as db:
        entry = await store_secret(
            db,
            name="openai_key",
            provider="openai",
            plaintext_secret="sk-test-secret-12345",
        )
        assert entry.encrypted_secret != "sk-test-secret-12345"

        decrypted = await get_secret(db, "openai_key")
        assert decrypted == "sk-test-secret-12345"

        deleted = await delete_secret(db, "openai_key")
        assert deleted is True
        assert await get_secret(db, "openai_key") is None


async def test_phase1_security_regressions(client: TestClient) -> None:
    # ERR-SEC-01: Empty granted_scopes must NEVER escalate to default privileges
    from app.agent import AgentEngine, task_state_manager

    _, steps = __import__("app.agent.planner", fromlist=["plan_agent_task"]).plan_agent_task("Open Notepad")
    task, _ = task_state_manager.create_task("Open Notepad", "en", None, steps, allow_duplicate=True)
    factory = get_session_factory()
    async with factory() as db:
        await AgentEngine().execute_task(db, task, source_device_id="dev_empty", granted_scopes=[])
    assert task.status == "failed"
    assert "Missing required scope" in (task.error or "")

    # ERR-SEC-02 & ERR-SEC-04: Low-privilege device cannot mutate autonomy, emergency-resume, or agent tasks
    low = pair_device(client, device_name="LowPriv", platform="web", scopes=["device:read"])
    low_headers = {"Authorization": f"Bearer {low['access_token']}"}
    assert client.put("/api/v1/security/autonomy", json={"mode": "full_autonomy"}, headers=low_headers).status_code == 403
    assert client.post("/api/v1/security/emergency-resume", headers=low_headers).status_code == 403
    assert client.post("/api/v1/agent/tasks", json={"goal": "Open Notepad"}, headers=low_headers).status_code == 403

    # ERR-SEC-04: Device without device:read/device:manage cannot read audit logs
    no_read = pair_device(client, device_name="NoRead", platform="web", scopes=["command:execute"])
    assert client.get("/api/v1/audit", headers={"Authorization": f"Bearer {no_read['access_token']}"}).status_code == 403

    # ERR-SEC-03: Device cannot resolve another device's confirmation without device:manage
    owner = pair_device(client, device_name="Owner", platform="web", scopes=["command:execute", "device:read", "device:manage", "desktop:control"])
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    client.put("/api/v1/security/autonomy", json={"mode": "supervised"}, headers=owner_headers)
    cmd = client.post("/api/v1/commands", json={"text": "open notepad"}, headers=owner_headers).json()
    conf_id = cmd["confirmation_id"]
    other = pair_device(client, device_name="Other", platform="web", scopes=["command:execute", "device:read"])
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    res = client.post(
        f"/api/v1/confirmations/{conf_id}/resolve",
        json={"decision": "approve"},
        headers=other_headers,
    )
    assert res.status_code == 403
