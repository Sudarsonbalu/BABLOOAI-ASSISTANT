"""Device pairing, JWT issuance, and FastAPI auth dependencies."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models.entities import Device, PairingCode, new_id, utc_now
from app.db.session import get_db
from app.security.audit import record_audit_event
from app.security.permissions import PERMISSION_REGISTRY

_bearer = HTTPBearer(auto_error=False)


def create_access_token(device_id: str, platform: str, scopes: list[str]) -> str:
    """Create a signed JWT access token for an authenticated device."""
    settings = get_settings()
    now = utc_now()
    payload: dict[str, Any] = {
        "sub": device_id,
        "platform": platform,
        "scopes": scopes,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


async def init_pairing(
    db: AsyncSession,
    *,
    device_name: str,
    platform: str,
    requested_scopes: list[str],
    ttl_minutes: int = 10,
) -> PairingCode:
    """Generate a short-lived one-time pairing code with validated scopes."""
    valid_scopes = [s for s in requested_scopes if s in PERMISSION_REGISTRY]
    if not valid_scopes:
        valid_scopes = ["command:execute", "device:read", "memory:read"]

    code = secrets.token_hex(4).upper()
    pairing = PairingCode(
        code=code,
        device_name=device_name,
        platform=platform,
        requested_scopes=valid_scopes,
        used=False,
        expires_at=utc_now() + timedelta(minutes=ttl_minutes),
    )
    db.add(pairing)
    await db.commit()
    return pairing


async def complete_pairing(
    db: AsyncSession,
    *,
    code: str,
    capabilities: list[str],
) -> tuple[Device, str]:
    """Exchange a valid pairing code for a registered Device and JWT access token."""
    stmt = select(PairingCode).where(PairingCode.code == code.upper())
    result = await db.execute(stmt)
    pairing = result.scalar_one_or_none()

    if pairing is None or pairing.used:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or used pairing code.")

    exp = pairing.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= utc_now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pairing code expired.")

    pairing.used = True
    device = Device(
        id=new_id(pairing.platform[:3]),
        name=pairing.device_name,
        platform=pairing.platform,
        capabilities=capabilities,
        granted_scopes=pairing.requested_scopes,
        is_active=True,
        last_seen_at=utc_now(),
    )
    db.add(device)
    await db.flush()

    await record_audit_event(
        db,
        event_type="device.paired",
        actor_device_id=device.id,
        target_device_id=device.id,
        outcome="allowed",
        details={"platform": device.platform, "scopes": device.granted_scopes},
    )
    await db.commit()

    token = create_access_token(device.id, device.platform, device.granted_scopes)
    return device, token


async def get_current_device(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> Device:
    """FastAPI dependency returning the authenticated active Device."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    payload = decode_token(credentials.credentials)
    device_id = payload.get("sub")
    if not device_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")

    stmt = select(Device).where(Device.id == device_id, Device.is_active.is_(True))
    result = await db.execute(stmt)
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Device inactive or unknown.")

    device.last_seen_at = utc_now()
    await db.commit()
    return device
