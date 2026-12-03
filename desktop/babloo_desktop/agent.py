"""Authenticated WebSocket daemon for BABLOO Windows Desktop Agent."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

import httpx
import psutil
import websockets

from babloo_desktop.config import (
    DesktopConfig,
    clear_credentials,
    load_credentials,
    save_credentials,
)
from babloo_desktop.executor import execute_desktop_action

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [BABLOO-DESKTOP] %(levelname)s %(message)s",
)
logger = logging.getLogger("babloo_desktop")


async def ensure_paired(cfg: DesktopConfig) -> dict[str, str]:
    """Load existing device credentials or pair this Windows PC with the backend."""
    creds = load_credentials()
    if creds is not None:
        return creds

    scopes = [
        "command:execute",
        "device:read",
        "desktop:control",
        "desktop:media",
    ]
    async with httpx.AsyncClient(timeout=10.0) as client:
        init_resp = await client.post(
            f"{cfg.backend_url}/api/v1/auth/pair/init",
            json={
                "device_name": cfg.device_name,
                "platform": "windows",
                "requested_scopes": scopes,
            },
        )
        init_resp.raise_for_status()
        code = init_resp.json()["code"]

        comp_resp = await client.post(
            f"{cfg.backend_url}/api/v1/auth/pair/complete",
            json={
                "code": code,
                "capabilities": ["desktop_app_launch", "url_open", "window_focus", "telemetry"],
            },
        )
        comp_resp.raise_for_status()
        data = comp_resp.json()
        save_credentials(data["device_id"], data["access_token"])
        logger.info("Paired Windows agent as %s", data["device_id"])
        return {"device_id": data["device_id"], "access_token": data["access_token"]}


async def run_agent(cfg: DesktopConfig | None = None) -> None:
    """Connect to BABLOO backend WebSocket, send heartbeats, and execute verified actions."""
    config = cfg or DesktopConfig()
    backoff = 1.0

    while True:
        try:
            creds = await ensure_paired(config)
            ws_base = config.backend_url.replace("http://", "ws://").replace("https://", "wss://")
            ws_url = f"{ws_base}/ws/v1/connect?token={creds['access_token']}"

            async with websockets.connect(ws_url) as ws:
                logger.info("Connected to BABLOO backend as %s", creds["device_id"])
                backoff = 1.0

                async def heartbeat_loop() -> None:
                    prev_net = psutil.net_io_counters()
                    while True:
                        await asyncio.sleep(config.heartbeat_seconds)
                        curr_net = psutil.net_io_counters()
                        up_kbps = round((curr_net.bytes_sent - prev_net.bytes_sent) / config.heartbeat_seconds / 1024, 1)
                        down_kbps = round((curr_net.bytes_recv - prev_net.bytes_recv) / config.heartbeat_seconds / 1024, 1)
                        prev_net = curr_net
                        mem = psutil.virtual_memory()
                        bat = psutil.sensors_battery()
                        await ws.send(
                            json.dumps(
                                {
                                    "event_id": f"win_hb_{int(datetime.now(timezone.utc).timestamp())}",
                                    "type": "device.heartbeat",
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                    "payload": {
                                        "platform": "windows",
                                        "cpu_percent": psutil.cpu_percent(interval=None),
                                        "ram_percent": mem.percent,
                                        "battery_percent": round(bat.percent, 1) if bat else None,
                                        "net_up_kbps": max(0.0, up_kbps),
                                        "net_down_kbps": max(0.0, down_kbps),
                                        "gpu_percent": None,
                                        "temperature_c": None,
                                    },
                                }
                            )
                        )

                hb_task = asyncio.create_task(heartbeat_loop())
                try:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if msg.get("type") == "action.execute":
                            payload = msg.get("payload", {})
                            action_id = payload.get("action_id")
                            action_name = payload.get("action_name", "")
                            params = payload.get("parameters", {})
                            logger.info("Executing %s (%s)", action_name, action_id)
                            try:
                                result = await asyncio.to_thread(execute_desktop_action, action_name, params)
                            except Exception as exc:
                                logger.exception("Unhandled desktop execution error for %s", action_name)
                                result = {
                                    "executed": False,
                                    "verified": False,
                                    "message": f"Desktop execution error for '{action_name}': {exc}",
                                }
                            await ws.send(
                                json.dumps(
                                    {
                                        "event_id": f"win_res_{action_id}",
                                        "type": "action.result",
                                        "timestamp": datetime.now(timezone.utc).isoformat(),
                                        "payload": {"action_id": action_id, **result},
                                    }
                                )
                            )
                finally:
                    hb_task.cancel()

        except websockets.InvalidStatus as exc:
            if getattr(exc, "response", None) and exc.response.status_code in (401, 403):
                logger.warning("Device token rejected/revoked; clearing credentials to re-pair.")
                clear_credentials()
            logger.error("WebSocket rejected: %s", exc)
        except Exception as exc:
            logger.warning("Connection error (%s). Reconnecting in %.1fs...", exc, backoff)

        await asyncio.sleep(backoff)
        backoff = min(15.0, backoff * 2)


def main() -> None:
    asyncio.run(run_agent())


if __name__ == "__main__":
    main()
