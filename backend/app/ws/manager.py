"""WebSocket connection registry and verified action dispatch."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import WebSocket


class ConnectionManager:
    """Manages authenticated device WebSocket connections and pending action verifications."""

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}
        self._pending_actions: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._telemetry: dict[str, dict[str, Any]] = {}

    async def connect(self, device_id: str, websocket: WebSocket) -> None:
        old_ws = self._connections.get(device_id)
        await websocket.accept()
        self._connections[device_id] = websocket
        if old_ws is not None and old_ws is not websocket:
            try:
                await old_ws.close(code=4001)
            except Exception:
                pass

    def disconnect(self, device_id: str, websocket: WebSocket | None = None) -> None:
        if websocket is not None and self._connections.get(device_id) is not websocket:
            return
        self._connections.pop(device_id, None)
        self._telemetry.pop(device_id, None)

    def update_telemetry(self, device_id: str, telemetry: dict[str, Any]) -> None:
        self._telemetry[device_id] = telemetry

    def get_latest_telemetry(self) -> dict[str, Any] | None:
        if not self._telemetry:
            return None
        # Prefer Windows telemetry if present
        for dev_id, data in self._telemetry.items():
            if data.get("platform") == "windows" or dev_id.startswith("win"):
                return {"device_id": dev_id, **data}
        dev_id, data = next(iter(self._telemetry.items()))
        return {"device_id": dev_id, **data}

    def is_connected(self, device_id: str) -> bool:
        return device_id in self._connections

    def connected_device_ids(self) -> list[str]:
        return list(self._connections.keys())

    async def send_event(
        self,
        device_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> bool:
        ws = self._connections.get(device_id)
        if ws is None:
            return False
        envelope = {
            "event_id": f"evt_{uuid4().hex[:16]}",
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source_device_id": "backend",
            "payload": payload,
        }
        await ws.send_json(envelope)
        return True

    async def dispatch_and_verify(
        self,
        target_device_id: str,
        action_name: str,
        parameters: dict[str, Any],
        *,
        timeout_seconds: float = 15.0,
    ) -> dict[str, Any]:
        """Dispatch an action over WebSocket and await verified action.result."""
        if not self.is_connected(target_device_id):
            is_windows = target_device_id.startswith("win") or action_name.startswith("desktop.")
            msg = (
                "Windows agent is offline. Please start BABLOO Desktop Agent."
                if is_windows
                else f"Target device '{target_device_id}' is not connected."
            )
            return {
                "executed": False,
                "verified": False,
                "message": msg,
            }

        action_id = f"act_{uuid4().hex[:16]}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending_actions[action_id] = future

        try:
            await self.send_event(
                target_device_id,
                "action.execute",
                {
                    "action_id": action_id,
                    "action_name": action_name,
                    "parameters": parameters,
                },
            )
            return await asyncio.wait_for(future, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            return {
                "executed": False,
                "verified": False,
                "message": f"Timed out waiting for verification of '{action_name}'.",
            }
        finally:
            self._pending_actions.pop(action_id, None)

    def resolve_action_result(self, action_id: str, result: dict[str, Any]) -> bool:
        """Complete a pending action verification future from an inbound WS action.result."""
        future = self._pending_actions.get(action_id)
        if future is not None and not future.done():
            future.set_result(result)
            return True
        return False


ws_manager = ConnectionManager()
