"""End-to-end FastAPI tests for BABLOO Windows Filesystem Integration."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

# Allow importing the real desktop filesystem module in backend tests
_DESKTOP_PKG_PARENT = str(Path(__file__).resolve().parents[2] / "desktop")
if _DESKTOP_PKG_PARENT not in sys.path:
    sys.path.insert(0, _DESKTOP_PKG_PARENT)

from babloo_desktop.filesystem import (  # noqa: E402
    delete_path,
    get_approved_roots,
    list_directory,
    make_directory,
    open_path_with_shell,
    search_filesystem,
)
from app.ws.manager import ws_manager  # noqa: E402
from tests.conftest import pair_device  # noqa: E402


def _pair_clients(client: TestClient) -> tuple[dict[str, str], dict]:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "desktop:control", "desktop:admin"],
    )
    win = pair_device(
        client,
        device_name="Windows PC",
        platform="windows",
        scopes=["command:execute", "device:read", "desktop:control", "desktop:admin"],
    )
    return {"Authorization": f"Bearer {web['access_token']}"}, win


def test_offline_windows_agent_reported_honestly(client: TestClient) -> None:
    headers, _win = _pair_clients(client)
    resp = client.get("/api/v1/files/roots", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["data"]["agent_online"] is False
    assert "offline" in body["error"].lower()
    assert body["operation_id"].startswith("fs_")


def test_real_filesystem_endpoints_end_to_end(client: TestClient, tmp_path: Path) -> None:
    headers, win = _pair_clients(client)
    extra = (tmp_path,)

    async def real_fs_dispatch(device_id, action_name, parameters, timeout_seconds=15.0):
        assert device_id == win["device_id"]
        if action_name == "desktop.files.roots":
            return {"executed": True, "verified": True, "evidence": {"roots": get_approved_roots(extra)}}
        if action_name == "desktop.files.list":
            return list_directory(parameters.get("path"), extra_roots=extra)
        if action_name == "desktop.files.search":
            return search_filesystem(
                parameters.get("query", ""), parameters.get("path"), extra_roots=extra
            )
        if action_name == "desktop.files.mkdir":
            return make_directory(parameters.get("path", ""), extra_roots=extra)
        if action_name == "desktop.files.open":
            with patch("babloo_desktop.filesystem.os.startfile", create=True):
                return open_path_with_shell(parameters.get("path", ""), extra_roots=extra)
        if action_name == "desktop.files.delete":
            return delete_path(
                parameters.get("path", ""),
                recursive=bool(parameters.get("recursive", False)),
                extra_roots=extra,
            )
        return {"executed": False, "verified": False, "message": "Unknown"}

    orig_connected = ws_manager.is_connected
    orig_dispatch = ws_manager.dispatch_and_verify
    ws_manager.is_connected = lambda dev_id: dev_id == win["device_id"]  # type: ignore[method-assign]
    ws_manager.dispatch_and_verify = AsyncMock(side_effect=real_fs_dispatch)  # type: ignore[method-assign]

    try:
        # 1. Roots (both /api/v1/files/roots and /api/files/roots)
        r1 = client.get("/api/v1/files/roots", headers=headers)
        r2 = client.get("/api/files/roots", headers=headers)
        assert r1.status_code == 200 and r1.json()["success"] is True
        assert r2.status_code == 200 and r2.json()["success"] is True
        assert any(root["kind"] == "drive" for root in r1.json()["data"]["roots"])

        # 2. Mkdir
        new_dir = tmp_path / "AgentRealDir"
        mk = client.post("/api/v1/files/mkdir", json={"path": str(new_dir)}, headers=headers)
        assert mk.status_code == 200
        assert mk.json()["success"] is True
        assert new_dir.is_dir()

        # Create a real file inside
        real_file = new_dir / "report.txt"
        real_file.write_text("real data", encoding="utf-8")

        # 3. List
        ls = client.get(f"/api/v1/files/list?path={new_dir}", headers=headers)
        assert ls.status_code == 200
        assert ls.json()["success"] is True
        assert [e["name"] for e in ls.json()["data"]["entries"]] == ["report.txt"]

        # 4. Search
        sr = client.get(f"/api/v1/files/search?query=report&path={tmp_path}", headers=headers)
        assert sr.status_code == 200
        assert sr.json()["success"] is True
        assert len(sr.json()["data"]["results"]) == 1

        # 5. Open
        op = client.post("/api/v1/files/open", json={"path": str(real_file)}, headers=headers)
        assert op.status_code == 200
        assert op.json()["success"] is True

        # 6. Path traversal & unauthorized path blocked
        trav = client.get(f"/api/v1/files/list?path={tmp_path}\\..\\Windows", headers=headers)
        assert trav.status_code == 200
        assert trav.json()["success"] is False

        sys_path = client.get(r"/api/v1/files/list?path=C:\Windows\System32", headers=headers)
        assert sys_path.status_code == 200
        assert sys_path.json()["success"] is False

        # 7. Delete requires confirmation & prevents duplicate destructive execution
        del_req = client.post(
            "/api/v1/files/delete", json={"path": str(real_file)}, headers=headers
        )
        assert del_req.status_code == 200
        del_body = del_req.json()
        assert del_body["success"] is False
        assert del_body["data"]["requires_confirmation"] is True
        conf_id = del_body["data"]["confirmation_id"]

        # Approve confirmation (which executes & verifies the delete)
        approve = client.post(
            f"/api/v1/confirmations/{conf_id}/resolve",
            json={"decision": "approve", "reason": "Verified delete"},
            headers=headers,
        )
        assert approve.status_code == 200
        assert approve.json()["status"] == "executed"
        assert approve.json()["execution"]["verified"] is True
        assert not real_file.exists()

        # Re-submitting delete with same confirmation_id is rejected (no duplicate execution)
        dup_del = client.post(
            "/api/v1/files/delete",
            json={"path": str(real_file), "confirmation_id": conf_id},
            headers=headers,
        )
        assert dup_del.status_code == 200
        assert dup_del.json()["success"] is False
    finally:
        ws_manager.is_connected = orig_connected  # type: ignore[method-assign]
        ws_manager.dispatch_and_verify = orig_dispatch  # type: ignore[method-assign]
