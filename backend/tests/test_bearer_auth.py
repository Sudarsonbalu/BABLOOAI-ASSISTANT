"""Automated tests for Bearer JWT authentication, expiry, 401/403, and pairing->filesystem flow."""

from __future__ import annotations

from datetime import timedelta

import jwt
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db.models.entities import utc_now
from app.ws.manager import ws_manager
from tests.conftest import pair_device


def test_missing_bearer_token_returns_401_on_all_filesystem_endpoints(client: TestClient) -> None:
    endpoints = [
        ("GET", "/api/files/roots", None),
        ("GET", "/api/files/list", None),
        ("GET", "/api/files/search?query=test", None),
        ("POST", "/api/files/mkdir", {"path": "Documents/Test"}),
        ("POST", "/api/files/open", {"path": "Documents/Test"}),
        ("DELETE", "/api/files/delete", {"path": "Documents/Test"}),
        ("GET", "/api/v1/files/roots", None),
    ]
    for method, url, payload in endpoints:
        resp = client.request(method, url, json=payload)
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Missing Bearer authentication token."


def test_invalid_and_expired_tokens_return_401(client: TestClient) -> None:
    # 1. Invalid / malformed token
    bad = client.get("/api/files/roots", headers={"Authorization": "Bearer not-a-valid-jwt"})
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid or expired authentication token."

    # 2. Expired token
    settings = get_settings()
    expired_payload = {
        "sub": "web_test123",
        "platform": "web",
        "scopes": ["desktop:control"],
        "type": "access",
        "iat": int((utc_now() - timedelta(hours=2)).timestamp()),
        "exp": int((utc_now() - timedelta(minutes=5)).timestamp()),
    }
    expired_jwt = jwt.encode(
        expired_payload, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )
    exp_resp = client.get(
        "/api/files/roots", headers={"Authorization": f"Bearer {expired_jwt}"}
    )
    assert exp_resp.status_code == 401
    assert exp_resp.json()["detail"] == "Invalid or expired authentication token."


def test_authenticated_unauthorized_device_returns_403(client: TestClient) -> None:
    # Device paired only with memory:read (no desktop:control or desktop:admin)
    limited = pair_device(
        client,
        device_name="Limited Client",
        platform="web",
        scopes=["memory:read"],
    )
    headers = {"Authorization": f"Bearer {limited['access_token']}"}

    r_roots = client.get("/api/files/roots", headers=headers)
    assert r_roots.status_code == 403

    r_del = client.request(
        "DELETE", "/api/files/delete", json={"path": "Documents/foo.txt"}, headers=headers
    )
    assert r_del.status_code == 403


def test_pairing_followed_by_authenticated_filesystem_access(client: TestClient) -> None:
    # Pair Web HUD via real /auth/pair/init and /auth/pair/complete flow
    init_resp = client.post(
        "/api/v1/auth/pair/init",
        json={
            "device_name": "Web HUD Auth Test",
            "platform": "web",
            "requested_scopes": ["command:execute", "device:read", "desktop:control", "desktop:admin"],
        },
    )
    assert init_resp.status_code == 200
    code = init_resp.json()["code"]

    complete_resp = client.post(
        "/api/v1/auth/pair/complete",
        json={"code": code, "capabilities": ["web-hud"]},
    )
    assert complete_resp.status_code == 200
    token = complete_resp.json()["access_token"]
    assert token

    win = pair_device(
        client,
        device_name="Windows PC",
        platform="windows",
        scopes=["command:execute", "device:read", "desktop:control", "desktop:admin"],
    )
    orig_connected = ws_manager.is_connected
    ws_manager.is_connected = lambda dev_id: dev_id == win["device_id"]  # type: ignore[method-assign]
    try:
        # Valid token succeeds past auth (reaches dispatch or returns agent offline if mocked)
        auth_resp = client.get(
            "/api/files/roots",
            headers={"Authorization": f"Bearer {token}"},
        )
        # Since ws_manager.dispatch_and_verify isn't mocked with a live WS, it returns 200 with structured response
        assert auth_resp.status_code == 200
        assert "operation_id" in auth_resp.json()
    finally:
        ws_manager.is_connected = orig_connected  # type: ignore[method-assign]
