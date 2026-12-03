"""Configuration and local credential persistence for BABLOO Desktop Agent."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CREDS_FILE = DATA_DIR / "device_credentials.json"


@dataclass
class DesktopConfig:
    backend_url: str = os.getenv("BABLOO_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
    device_name: str = os.getenv("BABLOO_DESKTOP_NAME", "BABLOO Windows PC")
    heartbeat_seconds: float = 15.0


def load_credentials() -> dict[str, str] | None:
    if not CREDS_FILE.exists():
        return None
    try:
        data = json.loads(CREDS_FILE.read_text(encoding="utf-8"))
        if data.get("device_id") and data.get("access_token"):
            return data
    except Exception:
        return None
    return None


def save_credentials(device_id: str, access_token: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CREDS_FILE.write_text(
        json.dumps({"device_id": device_id, "access_token": access_token}, indent=2),
        encoding="utf-8",
    )


def clear_credentials() -> None:
    if CREDS_FILE.exists():
        CREDS_FILE.unlink()
