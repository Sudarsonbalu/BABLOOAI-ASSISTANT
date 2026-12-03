"""Automated tests for Phase 3 mobile & iOS backend extensions."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.intent import detect_language, plan_command
from tests.conftest import pair_device


def test_tamil_and_english_mobile_intent_planning() -> None:
    assert detect_language("வணக்கம் பாப்லூ") == "ta"

    p_app = plan_command("Hey BABLOO, open WhatsApp", default_target_platform="android")
    assert p_app.action_name == "android.app.launch"
    assert p_app.parameters["app_name"] == "whatsapp"

    p_ios = plan_command("Open YouTube", default_target_platform="ios")
    assert p_ios.action_name == "ios.url.open"
    assert p_ios.target_platform == "ios"

    p_wifi = plan_command("Turn on Wi-Fi", default_target_platform="android")
    assert p_wifi.action_name == "android.settings.open"
    assert p_wifi.parameters["panel"] == "wifi"

    p_bat = plan_command("Tell me my battery level", default_target_platform="android")
    assert p_bat.action_name == "mobile.battery.read"

    p_vol = plan_command("Set volume to 50 percent", default_target_platform="android")
    assert p_vol.action_name == "mobile.volume.set"
    assert p_vol.parameters["percent"] == 50

    p_reply = plan_command(
        "BABLOO, reply to Arun saying I will call him later",
        default_target_platform="android",
    )
    assert p_reply.action_name == "mobile.notification.reply"
    assert p_reply.parameters["recipient"] == "Arun"
    assert p_reply.parameters["message"] == "I will call him later"


def test_notification_reply_requires_confirmation_and_never_fakes_send(client: TestClient) -> None:
    paired = pair_device(
        client,
        device_name="Sudarson Android",
        platform="android",
        scopes=["command:execute", "device:read", "android:control", "android:notifications"],
    )
    headers = {"Authorization": f"Bearer {paired['access_token']}"}

    # Sync a notification
    sync_resp = client.post(
        "/api/v1/mobile/notifications/sync",
        json={
            "notifications": [
                {
                    "notification_key": "notif_wa_1",
                    "package_name": "com.whatsapp",
                    "app_name": "WhatsApp",
                    "sender": "Arun",
                    "preview": "Call me when free",
                    "can_reply": True,
                }
            ]
        },
        headers=headers,
    )
    assert sync_resp.status_code == 200
    assert sync_resp.json()["synced"] == 1

    # Submit reply command -> must pause for confirmation, NOT claim sent
    cmd_resp = client.post(
        "/api/v1/commands",
        json={"text": "BABLOO, reply to Arun saying I will call him later"},
        headers=headers,
    )
    assert cmd_resp.status_code == 200
    data = cmd_resp.json()
    assert data["status"] == "awaiting_confirmation"
    assert data["requires_confirmation"] is True
    assert data["action_executed"] is False
    assert data["verified"] is False


def test_ios_pairing_permission_sync_and_device_revocation(client: TestClient) -> None:
    paired = pair_device(
        client,
        device_name="Sudarson iPhone",
        platform="ios",
        scopes=["command:execute", "device:read", "ios:control"],
    )
    device_id = paired["device_id"]
    headers = {"Authorization": f"Bearer {paired['access_token']}"}

    perm_resp = client.post(
        f"/api/v1/devices/{device_id}/permissions/sync",
        json={
            "permissions": [
                {
                    "permission_key": "ios.face_id",
                    "status": "granted",
                    "rationale": "Biometric lock for sensitive actions",
                },
                {
                    "permission_key": "android.notification_listener",
                    "status": "not_applicable",
                    "rationale": "iOS restricts cross-app notification reading",
                },
            ]
        },
        headers=headers,
    )
    assert perm_resp.status_code == 200
    assert perm_resp.json()["synced"] == 2

    # Revoke device -> subsequent requests must fail 401
    rev_resp = client.delete(f"/api/v1/devices/{device_id}", headers=headers)
    assert rev_resp.status_code == 200
    assert rev_resp.json()["revoked"] is True

    after_rev = client.get("/api/v1/devices", headers=headers)
    assert after_rev.status_code == 401
