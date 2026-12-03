"""Authenticated Windows filesystem API endpoints for BABLOO."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.entities import ActionConfirmation, Device
from app.db.session import get_db
from app.security.audit import record_audit_event
from app.security.auth import get_current_device
from app.security.autonomy import get_autonomy_state
from app.security.confirmation import create_confirmation
from app.security.permissions import check_permission
from app.ws.manager import ws_manager

files_v1_router = APIRouter(prefix="/api/v1/files", tags=["files"])
files_alias_router = APIRouter(prefix="/api/files", tags=["files"], include_in_schema=False)

# Prevent duplicate execution of destructive delete confirmations
_executed_delete_confirmations: set[str] = set()


class FilesystemResponse(BaseModel):
    success: bool
    data: Any = None
    error: str | None = None
    operation_id: str


class FileMkdirRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=1024)


class FileOpenRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=1024)


class FileDeleteRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=1024)
    recursive: bool = False
    confirmation_id: str | None = None


async def _resolve_online_windows_device(db: AsyncSession) -> tuple[str | None, bool]:
    """Return (device_id, is_online) for the active Windows desktop agent."""
    stmt = (
        select(Device)
        .where(Device.platform == "windows", Device.is_active.is_(True))
        .order_by(Device.last_seen_at.desc())
    )
    result = await db.execute(stmt)
    devices = result.scalars().all()
    for dev in devices:
        if ws_manager.is_connected(dev.id):
            return dev.id, True
    if devices:
        return devices[0].id, False
    return None, False


async def _dispatch_fs_operation(
    db: AsyncSession,
    current_device: Device,
    action_name: str,
    parameters: dict[str, Any],
) -> FilesystemResponse:
    """Validate security gates, dispatch to Windows Agent, audit, and return consistent response."""
    operation_id = f"fs_{uuid4().hex[:16]}"

    if get_autonomy_state().emergency_halted:
        msg = "Emergency halt is active; filesystem operations are blocked."
        await record_audit_event(
            db,
            event_type="files.blocked",
            actor_device_id=current_device.id,
            action_name=action_name,
            outcome="blocked",
            details={"operation_id": operation_id, "reason": msg},
        )
        await db.commit()
        return FilesystemResponse(success=False, data=None, error=msg, operation_id=operation_id)

    allowed, reason, policy = check_permission(current_device.granted_scopes, action_name, "windows")
    if not allowed or policy is None:
        await record_audit_event(
            db,
            event_type="files.denied",
            actor_device_id=current_device.id,
            action_name=action_name,
            outcome="denied",
            details={"operation_id": operation_id, "reason": reason},
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

    target_device_id, is_online = await _resolve_online_windows_device(db)
    if not target_device_id or not is_online:
        msg = "Windows agent is offline. Please start BABLOO Desktop Agent."
        await record_audit_event(
            db,
            event_type="files.agent_offline",
            actor_device_id=current_device.id,
            target_device_id=target_device_id,
            action_name=action_name,
            risk_level=policy.risk_level.value,
            outcome="failed",
            details={"operation_id": operation_id, "reason": msg},
        )
        await db.commit()
        return FilesystemResponse(
            success=False,
            data={"agent_online": False, "error_code": "agent_offline"},
            error=msg,
            operation_id=operation_id,
        )

    result = await ws_manager.dispatch_and_verify(
        target_device_id,
        action_name,
        parameters,
        timeout_seconds=15.0,
    )
    ok = bool(result.get("executed") and result.get("verified"))
    await record_audit_event(
        db,
        event_type=f"files.{action_name.split('.')[-1]}",
        actor_device_id=current_device.id,
        target_device_id=target_device_id,
        action_name=action_name,
        risk_level=policy.risk_level.value,
        outcome="executed" if ok else "failed",
        details={
            "operation_id": operation_id,
            "parameters": parameters,
            "error_code": result.get("error_code"),
            "message": result.get("message"),
        },
    )
    await db.commit()

    if ok:
        return FilesystemResponse(
            success=True,
            data=result.get("evidence"),
            error=None,
            operation_id=operation_id,
        )
    return FilesystemResponse(
        success=False,
        data={"error_code": result.get("error_code") or "operation_failed"},
        error=str(result.get("message") or "Filesystem operation failed."),
        operation_id=operation_id,
    )


async def _handle_roots(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    return await _dispatch_fs_operation(db, current_device, "desktop.files.roots", {})


async def _handle_list(
    path: str | None = Query(default=None),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    return await _dispatch_fs_operation(db, current_device, "desktop.files.list", {"path": path})


async def _handle_search(
    query: str = Query(..., min_length=1, max_length=256),
    path: str | None = Query(default=None),
    max_results: int = Query(default=50, ge=1, le=200),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    return await _dispatch_fs_operation(
        db,
        current_device,
        "desktop.files.search",
        {"query": query, "path": path, "max_results": max_results},
    )


async def _handle_mkdir(
    body: FileMkdirRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    return await _dispatch_fs_operation(
        db, current_device, "desktop.files.mkdir", {"path": body.path}
    )


async def _handle_open(
    body: FileOpenRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    return await _dispatch_fs_operation(
        db, current_device, "desktop.files.open", {"path": body.path}
    )


async def _handle_delete(
    body: FileDeleteRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> FilesystemResponse:
    operation_id = f"fs_{uuid4().hex[:16]}"

    allowed, reason, policy = check_permission(
        current_device.granted_scopes, "desktop.files.delete", "windows"
    )
    if not allowed or policy is None:
        await record_audit_event(
            db,
            event_type="files.denied",
            actor_device_id=current_device.id,
            action_name="desktop.files.delete",
            outcome="denied",
            details={"operation_id": operation_id, "reason": reason},
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

    if get_autonomy_state().emergency_halted:
        await record_audit_event(
            db,
            event_type="files.emergency_halted",
            actor_device_id=current_device.id,
            action_name="desktop.files.delete",
            outcome="blocked",
            details={"operation_id": operation_id, "path": body.path},
        )
        await db.commit()
        return FilesystemResponse(
            success=False,
            data={"error_code": "emergency_halted"},
            error="Emergency halt is active; destructive file deletion is blocked.",
            operation_id=operation_id,
        )

    if not body.confirmation_id:
        target_device_id, _ = await _resolve_online_windows_device(db)
        conf = await create_confirmation(
            db,
            command_id=operation_id,
            source_device_id=current_device.id,
            target_device_id=target_device_id or "windows",
            action_name="desktop.files.delete",
            parameters={"path": body.path, "recursive": body.recursive},
            risk_level=policy.risk_level.value,
        )
        await db.commit()
        return FilesystemResponse(
            success=False,
            data={
                "requires_confirmation": True,
                "confirmation_id": conf.id,
                "path": body.path,
            },
            error="Explicit confirmation is required for destructive file or folder deletion.",
            operation_id=operation_id,
        )

    if body.confirmation_id in _executed_delete_confirmations:
        return FilesystemResponse(
            success=False,
            data={"error_code": "duplicate_destructive_operation"},
            error="Duplicate destructive operation prevented: confirmation already executed.",
            operation_id=operation_id,
        )

    stmt = select(ActionConfirmation).where(ActionConfirmation.id == body.confirmation_id)
    res = await db.execute(stmt)
    conf = res.scalar_one_or_none()
    if conf is None:
        return FilesystemResponse(
            success=False,
            data={"error_code": "confirmation_not_approved"},
            error="Delete confirmation is missing or not approved.",
            operation_id=operation_id,
        )
    if conf.status == "executed":
        return FilesystemResponse(
            success=False,
            data={"error_code": "duplicate_destructive_operation"},
            error="Duplicate destructive operation prevented: confirmation already executed.",
            operation_id=operation_id,
        )
    is_admin = "device:manage" in current_device.granted_scopes or "*" in current_device.granted_scopes
    if conf.source_device_id != current_device.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to use another device's delete confirmation.",
        )
    if conf.status != "approved":
        return FilesystemResponse(
            success=False,
            data={"error_code": "confirmation_not_approved"},
            error="Delete confirmation is missing or not approved.",
            operation_id=operation_id,
        )
    if (
        conf.action_name != "desktop.files.delete"
        or conf.parameters.get("path") != body.path
        or bool(conf.parameters.get("recursive", False)) != bool(body.recursive)
    ):
        return FilesystemResponse(
            success=False,
            data={"error_code": "confirmation_mismatch"},
            error="Confirmation does not match the requested delete path or recursive flag.",
            operation_id=operation_id,
        )

    dispatch_resp = await _dispatch_fs_operation(
        db,
        current_device,
        "desktop.files.delete",
        {"path": body.path, "recursive": body.recursive},
    )
    if dispatch_resp.success:
        _executed_delete_confirmations.add(body.confirmation_id)
        conf.status = "executed"
        await db.commit()
    return dispatch_resp


for r in (files_v1_router, files_alias_router):
    r.add_api_route("/roots", _handle_roots, methods=["GET"], response_model=FilesystemResponse)
    r.add_api_route("/list", _handle_list, methods=["GET"], response_model=FilesystemResponse)
    r.add_api_route("/search", _handle_search, methods=["GET"], response_model=FilesystemResponse)
    r.add_api_route("/mkdir", _handle_mkdir, methods=["POST"], response_model=FilesystemResponse)
    r.add_api_route("/open", _handle_open, methods=["POST"], response_model=FilesystemResponse)
    r.add_api_route("/delete", _handle_delete, methods=["DELETE", "POST"], response_model=FilesystemResponse)
