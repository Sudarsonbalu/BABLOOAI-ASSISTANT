"""BABLOO API v1 REST routers and WebSocket endpoint."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.agent import agent_engine, plan_agent_task, task_state_manager
from app.agent.planner import plan_agent_task_with_gemini
from app.agent.state import _iso_now
from app.api.v1.schemas import (
    AgentTaskCreateRequest,
    AutonomyUpdateRequest,
    CommandRequest,
    CommandResponse,
    ConfirmationResolveRequest,
    MemoryCreateRequest,
    MemoryResponse,
    MobileAppSyncRequest,
    MobileNotificationSyncRequest,
    PairCompleteRequest,
    PairCompleteResponse,
    PairInitRequest,
    PairInitResponse,
    PermissionSyncRequest,
    ScopeUpdateRequest,
    VoiceSpeakRequest,
)
from app.config import get_settings
from app.core.intent import get_tool_registry_summary
from app.core.orchestrator import BablooOrchestrator
from app.core.persona import build_multilingual_system_prompt
from app.core.providers import get_llm_router
from app.db.models.entities import (
    ActionConfirmation,
    Device,
    DevicePermission,
    MobileApp,
    MobileNotification,
    utc_now,
)
from app.db.session import get_db, get_session_factory
from app.memory.store import create_memory, delete_memory, export_memories, search_memories
from app.security.audit import list_audit_logs, record_audit_event
from app.security.autonomy import get_autonomy_state, update_autonomy_state
from app.security.auth import complete_pairing, decode_token, get_current_device, init_pairing
from app.security.confirmation import list_pending_confirmations, resolve_confirmation
from app.security.permissions import PERMISSION_REGISTRY
from app.voice.gemini_live import get_gemini_live_status, relay_gemini_live_websocket
from app.voice.stt import STTUnavailableError, get_stt_capabilities, transcribe_audio_bytes
from app.voice.tts import TTSUnavailableError, get_tts_capabilities, synthesize_speech
from app.ws.manager import ws_manager

router = APIRouter(prefix="/api/v1")
ws_router = APIRouter()

_llm_router = get_llm_router()
_orchestrator = BablooOrchestrator(router=_llm_router)


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Return backend health, DB backend, Windows agent status, and AI provider availability."""
    settings = get_settings()
    providers = await _llm_router.provider_status()
    db_kind = "postgresql" if "postgresql" in settings.database_url else "sqlite"
    connected_ids = ws_manager.connected_device_ids()
    win_online = False
    if connected_ids:
        res = await db.execute(
            select(Device.id).where(Device.platform == "windows", Device.is_active.is_(True))
        )
        win_ids = set(res.scalars().all())
        win_online = any(cid in win_ids for cid in connected_ids)
    return {
        "status": "ok",
        "version": __version__,
        "db": db_kind,
        "providers": providers,
        "connected_devices": connected_ids,
        "windows_agent_online": win_online,
    }


@router.post("/auth/pair/init", response_model=PairInitResponse)
async def pair_init(
    body: PairInitRequest,
    db: AsyncSession = Depends(get_db),
) -> PairInitResponse:
    """Initialize device pairing and return a short-lived pairing code."""
    pairing = await init_pairing(
        db,
        device_name=body.device_name,
        platform=body.platform,
        requested_scopes=body.requested_scopes,
    )
    return PairInitResponse(
        code=pairing.code,
        expires_at=pairing.expires_at,
        requested_scopes=pairing.requested_scopes,
    )


@router.post("/auth/pair/complete", response_model=PairCompleteResponse)
async def pair_complete(
    body: PairCompleteRequest,
    db: AsyncSession = Depends(get_db),
) -> PairCompleteResponse:
    """Complete pairing and issue a device JWT."""
    device, token = await complete_pairing(
        db,
        code=body.code,
        capabilities=body.capabilities,
    )
    return PairCompleteResponse(
        device_id=device.id,
        name=device.name,
        platform=device.platform,
        granted_scopes=device.granted_scopes,
        access_token=token,
    )


@router.get("/devices")
async def list_devices(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List registered devices and live WebSocket connection status."""
    if "device:read" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:read' scope.")
    result = await db.execute(select(Device))
    devices = result.scalars().all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "platform": d.platform,
            "capabilities": d.capabilities,
            "granted_scopes": d.granted_scopes,
            "is_active": d.is_active,
            "online": ws_manager.is_connected(d.id),
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        }
        for d in devices
    ]


@router.patch("/devices/{device_id}/scopes")
async def update_device_scopes(
    device_id: str,
    body: ScopeUpdateRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update granted capability scopes for a device."""
    if "device:manage" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:manage' scope.")
    result = await db.execute(select(Device).where(Device.id == device_id))
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    valid_scopes = [s for s in body.granted_scopes if s in PERMISSION_REGISTRY]
    device.granted_scopes = valid_scopes
    await db.commit()
    return {"device_id": device.id, "granted_scopes": device.granted_scopes}


@router.post("/devices/{device_id}/disconnect")
async def disconnect_device(
    device_id: str,
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    """Forcefully disconnect a device's active WebSocket session."""
    if (
        current_device.id != device_id
        and "device:manage" not in current_device.granted_scopes
        and "*" not in current_device.granted_scopes
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not permitted to disconnect device.")
    was_connected = ws_manager.is_connected(device_id)
    ws_manager.disconnect(device_id)
    return {"device_id": device_id, "disconnected": True, "was_connected": was_connected}


@router.delete("/devices/{device_id}")
async def revoke_device(
    device_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Revoke a paired device so its JWT is immediately invalidated."""
    if (
        current_device.id != device_id
        and "device:manage" not in current_device.granted_scopes
        and "*" not in current_device.granted_scopes
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:manage' scope.")
    result = await db.execute(select(Device).where(Device.id == device_id))
    device = result.scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found.")
    device.is_active = False
    ws_manager.disconnect(device_id)
    await record_audit_event(
        db,
        event_type="device.revoked",
        actor_device_id=current_device.id,
        target_device_id=device_id,
        outcome="allowed",
        details={"revoked_device": device_id},
    )
    await db.commit()
    return {"device_id": device_id, "revoked": True}


@router.post("/devices/{device_id}/permissions/sync")
async def sync_device_permissions(
    device_id: str,
    body: PermissionSyncRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Synchronize OS-level permission states reported by a mobile client."""
    if (
        current_device.id != device_id
        and "device:manage" not in current_device.granted_scopes
        and "*" not in current_device.granted_scopes
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot sync permissions for another device.")
    await db.execute(delete(DevicePermission).where(DevicePermission.device_id == device_id))
    for item in body.permissions:
        db.add(
            DevicePermission(
                device_id=device_id,
                permission_key=item.permission_key,
                status=item.status,
                rationale=item.rationale,
            )
        )
    await db.commit()
    return {"device_id": device_id, "synced": len(body.permissions)}


@router.post("/mobile/notifications/sync")
async def sync_mobile_notifications(
    body: MobileNotificationSyncRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Store explicitly permitted notification summaries from NotificationIntelligence."""
    if "android:notifications" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'android:notifications' scope.")
    await db.execute(delete(MobileNotification).where(MobileNotification.device_id == current_device.id))
    for n in body.notifications:
        db.add(
            MobileNotification(
                device_id=current_device.id,
                notification_key=n.notification_key,
                package_name=n.package_name,
                app_name=n.app_name,
                sender=n.sender,
                preview=n.preview,
                can_reply=n.can_reply,
            )
        )
    await db.commit()
    return {"device_id": current_device.id, "synced": len(body.notifications)}


@router.get("/mobile/notifications")
async def list_mobile_notifications(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List synced mobile notifications for the authenticated device."""
    result = await db.execute(
        select(MobileNotification).where(
            MobileNotification.device_id == current_device.id,
            MobileNotification.is_dismissed.is_(False),
        )
    )
    return [
        {
            "id": n.id,
            "notification_key": n.notification_key,
            "package_name": n.package_name,
            "app_name": n.app_name,
            "sender": n.sender,
            "preview": n.preview,
            "can_reply": n.can_reply,
            "received_at": n.received_at.isoformat(),
        }
        for n in result.scalars().all()
    ]


@router.post("/mobile/apps/sync")
async def sync_mobile_apps(
    body: MobileAppSyncRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Store launchable mobile applications reported by AppLauncher / iOS."""
    await db.execute(delete(MobileApp).where(MobileApp.device_id == current_device.id))
    for app_item in body.apps:
        db.add(
            MobileApp(
                device_id=current_device.id,
                package_or_scheme=app_item.package_or_scheme,
                display_name=app_item.display_name,
                is_supported_priority=app_item.is_supported_priority,
            )
        )
    await db.commit()
    return {"device_id": current_device.id, "synced": len(body.apps)}


@router.get("/mobile/apps")
async def list_mobile_apps(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List synced launchable mobile apps."""
    result = await db.execute(select(MobileApp).where(MobileApp.device_id == current_device.id))
    return [
        {
            "package_or_scheme": a.package_or_scheme,
            "display_name": a.display_name,
            "is_supported_priority": a.is_supported_priority,
        }
        for a in result.scalars().all()
    ]


@router.get("/telemetry")
async def get_live_telemetry(
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    """Return real telemetry streamed by connected Windows/Mobile agents (never fabricated)."""
    _ = current_device
    latest = ws_manager.get_latest_telemetry()
    if latest is None:
        return {"available": False, "reason": "No Windows or Mobile agent is currently streaming telemetry."}
    return {"available": True, **latest}


@router.get("/tools")
async def list_tools(current_device: Device = Depends(get_current_device)) -> list[dict[str, Any]]:
    """Return the allowlisted BABLOO tool/action registry."""
    _ = current_device
    return get_tool_registry_summary()


@router.get("/providers/status")
async def providers_status() -> dict[str, Any]:
    """Return safe Gemini AI Brain, Gemini Live Voice, and optional Ollama status (never exposes secrets)."""
    status_payload = await _llm_router.provider_status()
    status_payload["gemini_live"] = get_gemini_live_status()
    return status_payload


@router.get("/voice/status")
async def voice_status() -> dict[str, Any]:
    """Report Gemini Live Voice, Edge Neural TTS fallback, and STT capabilities."""
    return {
        "gemini_live": get_gemini_live_status(),
        "stt": get_stt_capabilities(),
        "tts": get_tts_capabilities(),
    }


@router.post("/voice/speak")
async def voice_speak(
    body: VoiceSpeakRequest,
    current_device: Device = Depends(get_current_device),
) -> Response:
    """Synthesize natural multilingual speech (prefers Indian Male Neural voices)."""
    _ = current_device
    try:
        audio = await synthesize_speech(
            body.text,
            language=body.language,
            rate=body.rate,
            voice_override=body.voice_override,
            use_cloud_override=body.use_cloud,
        )
        return Response(
            content=audio.audio_bytes,
            media_type=audio.media_type,
            headers={
                "X-Babloo-Voice": audio.voice_name,
                "X-Babloo-Voice-Provider": audio.provider,
                "X-Babloo-Locale": audio.locale,
            },
        )
    except TTSUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/voice/transcribe")
async def voice_transcribe(
    file: UploadFile = File(...),
    language: str = Form(default="auto"),
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    """Transcribe uploaded audio using faster-whisper or Gemini multimodal multilingual STT."""
    from app.voice.stt import transcribe_audio_smart

    _ = current_device
    audio_bytes = await file.read()
    try:
        result = await transcribe_audio_smart(
            audio_bytes,
            filename=file.filename or "audio.webm",
            language_hint=language,
        )
        return {
            "text": result.text,
            "language": result.language,
            "confidence": result.confidence,
            "provider": result.provider,
        }
    except STTUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/commands", response_model=CommandResponse)
async def submit_command(
    body: CommandRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> CommandResponse:
    """Execute the BABLOO security-first command pipeline."""
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")

    res = await _orchestrator.handle_command(
        db,
        text=body.text,
        source_device=current_device,
        session_id=body.session_id,
        target_device_id=body.target_device_id,
        preferred_provider=body.preferred_provider,
        preferred_language=body.preferred_language,
        dispatcher=ws_manager.dispatch_and_verify,
        request_id=body.request_id,
    )
    return CommandResponse(**res.__dict__)


@router.post("/commands/stream")
async def stream_command_chat(
    body: CommandRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream AI conversational tokens via SSE, or route executable commands through the orchestrator."""
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")

    from app.agent.planner import classify_intent
    from app.core.intent import plan_command

    planned = plan_command(body.text, default_target_platform=current_device.platform)
    should_orchestrate = (
        (
            planned.intent_type != "conversation"
            and (
                planned.action_name is not None
                or planned.intent_type
                in ("language_switch", "knowledge_learn", "knowledge_update", "live_info")
            )
        )
        or planned.conversational_intent
        in ("greeting", "status_chat", "help_query", "tamil_capability_query", "wellbeing_query")
        or classify_intent(body.text) != "general.conversation"
    )
    if should_orchestrate:
        res = await _orchestrator.handle_command(
            db,
            text=body.text,
            source_device=current_device,
            session_id=body.session_id,
            target_device_id=body.target_device_id,
            preferred_provider=body.preferred_provider,
            preferred_language=body.preferred_language,
            dispatcher=ws_manager.dispatch_and_verify,
            request_id=body.request_id,
        )

        async def orchestrated_stream():
            yield f"data: {json.dumps({'token': res.reply_text, 'language': res.language, 'command_result': res.__dict__})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(orchestrated_stream(), media_type="text/event-stream")

    from app.memory.store import add_conversation_turn

    lang_info = _orchestrator.detect_and_resolve_language(
        text=body.text,
        session_id=body.session_id,
        preferred_language=body.preferred_language,
    )
    effective_lang = lang_info["effective_language"]

    await add_conversation_turn(
        db,
        session_id=body.session_id,
        device_id=current_device.id,
        role="user",
        content=body.text,
        language=effective_lang,
    )
    messages, knowledge_ctx = await _orchestrator.build_ai_messages(
        db,
        text=body.text,
        session_id=body.session_id,
        response_language=effective_lang,
        source_device_id=current_device.id,
    )

    async def event_stream():
        # Emit centralized backend language resolution immediately before tokens
        yield f"data: {json.dumps({'token': '', 'language': effective_lang, 'confidence': lang_info['confidence']})}\n\n"
        full_parts: list[str] = []
        async for token in _llm_router.stream(messages, preferred=body.preferred_provider):
            full_parts.append(token)
            yield f"data: {json.dumps({'token': token, 'language': effective_lang})}\n\n"
        if knowledge_ctx and knowledge_ctx.get("citations"):
            cites = " · ".join(
                f"[{c['title']}]({c['url']})" for c in knowledge_ctx["citations"][:2]
            )
            full_text_so_far = "".join(full_parts)
            if cites and "http" not in full_text_so_far:
                cite_suffix = f"\n\nSources: {cites}"
                full_parts.append(cite_suffix)
                yield f"data: {json.dumps({'token': cite_suffix, 'language': effective_lang})}\n\n"
        meta = _llm_router.last_stream_meta
        yield f"data: {json.dumps({'token': '', 'language': effective_lang, 'provider': meta.get('provider'), 'model': meta.get('model'), 'router_state': meta.get('state'), 'is_fallback': meta.get('is_fallback')})}\n\n"
        full_reply = "".join(full_parts).strip()
        if full_reply:
            await add_conversation_turn(
                db,
                session_id=body.session_id,
                device_id=current_device.id,
                role="assistant",
                content=full_reply,
                language=effective_lang,
            )
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/confirmations/pending")
async def get_pending_confirmations(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List pending action confirmations."""
    is_admin = (
        "device:manage" in current_device.granted_scopes
        or "*" in current_device.granted_scopes
    )
    items = await list_pending_confirmations(db)

    # Only the originating device or an authorized admin can view a confirmation.
    if not is_admin:
        items = [
            item for item in items
            if item.source_device_id == current_device.id
        ]

    return [
        {
            "id": c.id,
            "command_id": c.command_id,
            "source_device_id": c.source_device_id,
            "target_device_id": c.target_device_id,
            "action_name": c.action_name,
            "parameters": c.parameters,
            "risk_level": c.risk_level,
            "status": c.status,
            "expires_at": c.expires_at.isoformat(),
        }
        for c in items
    ]


@router.post("/confirmations/{confirmation_id}/resolve")
async def resolve_pending_confirmation(
    confirmation_id: str,
    body: ConfirmationResolveRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Approve or deny a pending action; if approved, execute and verify it."""
    existing_conf = (
        await db.execute(select(ActionConfirmation).where(ActionConfirmation.id == confirmation_id))
    ).scalar_one_or_none()
    if existing_conf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmation not found.")

    is_admin = "device:manage" in current_device.granted_scopes or "*" in current_device.granted_scopes
    if existing_conf.source_device_id != current_device.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to resolve another device's confirmation.",
        )

    if existing_conf.status != "pending":
        return {
            "confirmation_id": existing_conf.id,
            "status": existing_conf.status,
            "action_executed": False,
            "verified": False,
            "duplicate_prevented": existing_conf.status in ("approved", "executed", "failed"),
        }

    confirmation = await resolve_confirmation(
        db,
        confirmation_id=confirmation_id,
        decision=body.decision,
        actor_device_id=current_device.id,
        reason=body.reason,
    )
    if confirmation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Confirmation not found.")

    linked_task = task_state_manager.get_task(confirmation.command_id)
    if confirmation.status != "approved":
        if linked_task and linked_task.status == "awaiting_confirmation":
            for st in linked_task.steps:
                if st.confirmation_id == confirmation.id:
                    st.status = "failed"
                    st.error = f"Confirmation {confirmation.status}."
                    st.completed_at = _iso_now()
            linked_task.status = "failed"
            linked_task.error = f"Confirmation {confirmation.status}."
            linked_task.completed_at = _iso_now()
            linked_task.add_log("warning", f"Step confirmation {confirmation.status}.")
        return {
            "confirmation_id": confirmation.id,
            "status": confirmation.status,
            "action_executed": False,
            "verified": False,
        }

    resolved_target_id = confirmation.target_device_id
    if confirmation.action_name.startswith("desktop.") and (
        not resolved_target_id or resolved_target_id == "windows" or not ws_manager.is_connected(resolved_target_id)
    ):
        online_win = await _orchestrator._resolve_target_device_for_plan(
            db, current_device, None, "windows"
        )
        if online_win and ws_manager.is_connected(online_win.id):
            resolved_target_id = online_win.id
            confirmation.target_device_id = resolved_target_id

    exec_result = await _orchestrator.execute_verified_action(
        db,
        command_id=confirmation.command_id,
        source_device_id=confirmation.source_device_id,
        target_device_id=resolved_target_id,
        action_name=confirmation.action_name,
        parameters=confirmation.parameters,
        risk_level=confirmation.risk_level,
        dispatcher=ws_manager.dispatch_and_verify,
    )
    if exec_result.verified:
        confirmation.status = "executed"
        await db.commit()
        if linked_task and linked_task.status == "awaiting_confirmation":
            for st in linked_task.steps:
                if st.confirmation_id == confirmation.id:
                    st.status = "completed"
                    st.result = exec_result.__dict__
                    st.completed_at = _iso_now()
                    linked_task.add_log("info", f"Confirmed step {st.index + 1} executed and verified.", st.index)
            await agent_engine.execute_task(
                db,
                linked_task,
                source_device_id=current_device.id,
                granted_scopes=list(current_device.granted_scopes),
            )
            await db.commit()
    else:
        confirmation.status = "failed"
        await db.commit()
        if linked_task and linked_task.status == "awaiting_confirmation":
            for st in linked_task.steps:
                if st.confirmation_id == confirmation.id:
                    st.status = "failed"
                    st.error = exec_result.reply_text
                    st.completed_at = _iso_now()
            linked_task.status = "failed"
            linked_task.error = exec_result.reply_text
            linked_task.completed_at = _iso_now()
        linked_task.completed_at = _iso_now()

    return {
        "confirmation_id": confirmation.id,
        "status": confirmation.status,
        "execution": exec_result.__dict__,
    }


@router.get("/memory", response_model=list[MemoryResponse])
async def get_memories(
    q: str | None = Query(default=None),
    scope: str | None = Query(default=None),
    category: str | None = Query(default=None),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[MemoryResponse]:
    """Search user-controlled memories."""
    if "memory:read" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'memory:read' scope.")
    items = await search_memories(db, query=q, scope=scope, category=category)
    return [MemoryResponse.model_validate(m, from_attributes=True) for m in items]


@router.post("/memory", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def post_memory(
    body: MemoryCreateRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    """Create a user-controlled memory item."""
    if "memory:write" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'memory:write' scope.")
    item = await create_memory(
        db,
        key=body.key,
        content=body.content,
        scope=body.scope,
        category=body.category,
        tags=body.tags,
        retention_policy=body.retention_policy,
        source_device_id=current_device.id,
    )
    return MemoryResponse.model_validate(item, from_attributes=True)


@router.delete("/memory/{memory_id}")
async def remove_memory(
    memory_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Permanently delete a memory item."""
    if "memory:write" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'memory:write' scope.")
    deleted = await delete_memory(db, memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
    return {"deleted": True, "memory_id": memory_id}


@router.post("/memory/export")
async def export_user_memory(
    scope: str | None = Query(default=None),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Export user memories as JSON."""
    if "memory:read" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'memory:read' scope.")
    items = await export_memories(db, scope=scope)
    return {"count": len(items), "items": items}


@router.get("/audit")
async def get_audit_trail(
    limit: int = Query(default=50, ge=1, le=200),
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return recent security and execution audit logs."""
    is_admin = "device:manage" in current_device.granted_scopes or "*" in current_device.granted_scopes
    if not is_admin and "device:read" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:read' or 'device:manage' scope.")
    logs = await list_audit_logs(
        db,
        limit=limit,
        actor_device_id=None if is_admin else current_device.id,
    )
    return [
        {
            "id": entry.id,
            "event_type": entry.event_type,
            "actor_device_id": entry.actor_device_id,
            "target_device_id": entry.target_device_id,
            "action_name": entry.action_name,
            "risk_level": entry.risk_level,
            "outcome": entry.outcome,
            "details": entry.details,
            "created_at": entry.created_at.isoformat(),
        }
        for entry in logs
    ]


@router.get("/security/autonomy")
async def get_autonomy_config(
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    """Return active autonomy mode, risk toggles, trusted actions/apps, and emergency status."""
    _ = current_device
    return get_autonomy_state().to_dict()


@router.put("/security/autonomy")
async def put_autonomy_config(
    body: AutonomyUpdateRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update autonomy mode and granular risk/trusted-action permissions."""
    if "device:manage" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:manage' scope.")
    state = update_autonomy_state(
        mode=body.mode,
        no_prompt_mode=body.no_prompt_mode,
        allow_low_risk_auto=body.allow_low_risk_auto,
        allow_medium_risk_auto=body.allow_medium_risk_auto,
        allow_high_risk_auto=body.allow_high_risk_auto,
        trusted_actions=body.trusted_actions,
        trusted_apps=body.trusted_apps,
    )
    await record_audit_event(
        db,
        event_type="security.autonomy_updated",
        actor_device_id=current_device.id,
        outcome="allowed",
        details=state.to_dict(),
    )
    await db.commit()
    return state.to_dict()


@router.post("/security/emergency-stop")
async def trigger_emergency_stop(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Immediately halt all autonomous execution across BABLOO."""
    state = update_autonomy_state(emergency_halted=True)
    await record_audit_event(
        db,
        event_type="security.emergency_stop",
        actor_device_id=current_device.id,
        outcome="allowed",
        details={"emergency_halted": True},
    )
    await db.commit()
    return state.to_dict()


@router.post("/security/emergency-resume")
async def resume_from_emergency_stop(
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Resume autonomous execution after an emergency stop."""
    if "device:manage" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'device:manage' scope.")
    state = update_autonomy_state(emergency_halted=False)
    await record_audit_event(
        db,
        event_type="security.emergency_resume",
        actor_device_id=current_device.id,
        outcome="allowed",
        details={"emergency_halted": False},
    )
    await db.commit()
    return state.to_dict()


@router.post("/agent/tasks")
async def create_agent_task(
    body: AgentTaskCreateRequest,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Plan and execute an autonomous multi-step agent task."""
    if "command:execute" not in current_device.granted_scopes and "*" not in current_device.granted_scopes:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing 'command:execute' scope.")
    language, steps = await plan_agent_task_with_gemini(body.goal)
    task, is_duplicate = task_state_manager.create_task(
        body.goal,
        language,
        body.target_device_id,
        steps,
        allow_duplicate=body.allow_duplicate,
    )
    if not is_duplicate and body.execute:
        await agent_engine.execute_task(
            db,
            task,
            source_device_id=current_device.id,
            granted_scopes=list(current_device.granted_scopes),
        )
        await db.commit()
    payload = task.to_dict()
    payload["duplicate_prevented"] = is_duplicate
    return payload


@router.get("/agent/tasks")
async def list_agent_tasks(
    limit: int = Query(default=25, ge=1, le=100),
    current_device: Device = Depends(get_current_device),
) -> list[dict[str, Any]]:
    """List recent autonomous agent tasks."""
    _ = current_device
    return [task.to_dict() for task in task_state_manager.list_tasks(limit=limit)]


@router.get("/agent/tasks/{task_id}")
async def get_agent_task(
    task_id: str,
    current_device: Device = Depends(get_current_device),
) -> dict[str, Any]:
    """Fetch a single autonomous agent task with step states and logs."""
    _ = current_device
    task = task_state_manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Agent task not found.")
    return task.to_dict()


@router.post("/agent/tasks/{task_id}/stop")
async def stop_agent_task(
    task_id: str,
    current_device: Device = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Stop an active or pending autonomous agent task immediately."""
    task = task_state_manager.cancel_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Agent task not found.")
    await record_audit_event(
        db,
        event_type="agent.task.stopped",
        actor_device_id=current_device.id,
        outcome="allowed",
        details={"task_id": task_id},
    )
    await db.commit()
    return task.to_dict()


@ws_router.websocket("/ws/v1/connect")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    """Authenticated bidirectional WebSocket channel for BABLOO devices."""
    try:
        payload = decode_token(token)
        device_id = payload.get("sub")
    except HTTPException:
        await websocket.close(code=4401)
        return

    if not device_id:
        await websocket.close(code=4401)
        return

    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(select(Device).where(Device.id == device_id, Device.is_active.is_(True)))
        device = result.scalar_one_or_none()
        if device is None:
            await websocket.close(code=4401)
            return

    await ws_manager.connect(device_id, websocket)
    await ws_manager.send_event(device_id, "system.state_sync", {"device_id": device_id, "status": "connected"})

    try:
        while True:
            message = await websocket.receive_json()
            msg_type = message.get("type")
            msg_payload = message.get("payload", {})

            if msg_type == "device.heartbeat":
                ws_manager.update_telemetry(device_id, msg_payload)
                async with factory() as db:
                    res = await db.execute(select(Device).where(Device.id == device_id))
                    dev = res.scalar_one_or_none()
                    if dev:
                        dev.last_seen_at = utc_now()
                        await db.commit()
                await ws_manager.send_event(device_id, "device.heartbeat_ack", {"ok": True})

            elif msg_type == "action.result":
                action_id = msg_payload.get("action_id")
                if action_id:
                    ws_manager.resolve_action_result(action_id, msg_payload)

            elif msg_type == "command.submit":
                text = msg_payload.get("text", "")
                if text:
                    async with factory() as db:
                        res = await db.execute(select(Device).where(Device.id == device_id, Device.is_active.is_(True)))
                        dev = res.scalar_one_or_none()
                        if dev is None:
                            await ws_manager.send_event(
                                device_id,
                                "command.error",
                                {"error": "Device is inactive or revoked."},
                            )
                            await websocket.close(code=4401)
                            break
                        if "command:execute" not in dev.granted_scopes and "*" not in dev.granted_scopes:
                            await ws_manager.send_event(
                                device_id,
                                "command.error",
                                {"error": "Missing 'command:execute' scope."},
                            )
                            continue
                        out = await _orchestrator.handle_command(
                            db,
                            text=text,
                            source_device=dev,
                            session_id=msg_payload.get("session_id", "ws"),
                            target_device_id=msg_payload.get("target_device_id"),
                            dispatcher=ws_manager.dispatch_and_verify,
                        )
                        await ws_manager.send_event(device_id, "command.result", out.__dict__)
    except WebSocketDisconnect:
        ws_manager.disconnect(device_id, websocket)


@ws_router.websocket("/ws/v1/voice/live")
async def gemini_live_voice_endpoint(websocket: WebSocket, token: str = Query(...)) -> None:
    """Authenticated bidirectional WebSocket for Gemini Live real-time audio conversations."""
    try:
        payload = decode_token(token)
        device_id = payload.get("sub")
    except HTTPException:
        await websocket.close(code=4401)
        return

    if not device_id:
        await websocket.close(code=4401)
        return

    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(select(Device).where(Device.id == device_id, Device.is_active.is_(True)))
        device = result.scalar_one_or_none()
        if device is None:
            await websocket.close(code=4401)
            return

    await websocket.accept()
    await relay_gemini_live_websocket(websocket, device_id)
