"""Gemini Live bidirectional voice session relay (16kHz PCM in, 24kHz PCM out)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from app.config import get_settings
from app.core.gemini_brain import classify_gemini_exception
from app.core.intent import detect_language

logger = logging.getLogger("babloo.voice")

_LIVE_SYSTEM_INSTRUCTION = (
    "You are BABLOO, an intelligent, warm, natural multilingual Personal AI Assistant. "
    "Automatically detect the user's spoken language (Tamil, Tanglish, English, Malayalam, Telugu, or Kannada) "
    "and respond in the SAME language the user spoke. "
    "For Tanglish (mixed Tamil and English), reply in natural conversational Tanglish preserving English technical terms. "
    "Wait patiently through brief natural pauses before concluding the user's turn. "
    "Keep spoken responses concise, clear, and helpful."
)

_live_state: dict[str, Any] = {
    "active_sessions": 0,
    "last_status": "idle",
    "last_error": None,
}


def get_gemini_live_status() -> dict[str, Any]:
    """Return safe Gemini Live Voice engine status (never exposes API key)."""
    settings = get_settings()
    configured = bool(settings.gemini_enabled and settings.gemini_live_enabled and settings.gemini_api_key.strip())
    return {
        "enabled": settings.gemini_live_enabled,
        "configured": configured,
        "voice_provider": settings.voice_provider,
        "voice_mode": settings.gemini_voice_mode,
        "model": settings.gemini_live_model,
        "input_mime_type": "audio/pcm;rate=16000",
        "output_sample_rate_hz": 24000,
        "active_sessions": _live_state["active_sessions"],
        "status": _live_state["last_status"] if configured else "unconfigured",
        "error": _live_state["last_error"],
    }


def build_live_connect_config() -> types.LiveConnectConfig:
    """Build the official Gemini LiveConnectConfig for native audio + transcription + tolerant VAD."""
    from app.core.gemini_brain import _build_babloo_function_declarations

    settings = get_settings()
    kwargs: dict[str, Any] = {
        "response_modalities": [types.Modality.AUDIO],
        "system_instruction": _LIVE_SYSTEM_INSTRUCTION,
        "tools": [types.Tool(function_declarations=_build_babloo_function_declarations())],
        "speech_config": types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Charon")
            )
        ),
        "input_audio_transcription": types.AudioTranscriptionConfig(),
        "output_audio_transcription": types.AudioTranscriptionConfig(),
    }

    realtime_cfg_cls = getattr(types, "RealtimeInputConfig", None)
    aad_cls = getattr(types, "AutomaticActivityDetection", None)
    if realtime_cfg_cls and aad_cls:
        aad_kwargs: dict[str, Any] = {
            "disabled": False,
            "prefix_padding_ms": settings.voice_vad_prefix_padding_ms,
            "silence_duration_ms": settings.voice_silence_timeout_ms,
        }
        start_sens = getattr(types, "StartSensitivity", None)
        end_sens = getattr(types, "EndSensitivity", None)
        if start_sens and hasattr(start_sens, "START_SENSITIVITY_LOW"):
            aad_kwargs["start_of_speech_sensitivity"] = start_sens.START_SENSITIVITY_LOW
        if end_sens and hasattr(end_sens, "END_SENSITIVITY_LOW"):
            aad_kwargs["end_of_speech_sensitivity"] = end_sens.END_SENSITIVITY_LOW
        kwargs["realtime_input_config"] = realtime_cfg_cls(
            automatic_activity_detection=aad_cls(**aad_kwargs)
        )

    return types.LiveConnectConfig(**kwargs)


async def relay_gemini_live_websocket(websocket: WebSocket, device_id: str) -> None:
    """Bridge an authenticated client WebSocket to a persistent Gemini Live API session."""
    settings = get_settings()
    api_key = (settings.gemini_api_key or "").strip()
    if not settings.gemini_enabled or not settings.gemini_live_enabled or not api_key:
        await websocket.send_json(
            {
                "type": "live.error",
                "error": "Gemini Live Voice is disabled or GEMINI_API_KEY is missing.",
            }
        )
        await websocket.close(code=4400)
        return

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1alpha"})
    config = build_live_connect_config()

    _live_state["active_sessions"] += 1
    _live_state["last_status"] = "connecting"
    _live_state["last_error"] = None
    session_start = time.monotonic()
    logger.info("voice.live.connect_start device_id=%s model=%s", device_id, settings.gemini_live_model)

    try:
        async with client.aio.live.connect(
            model=settings.gemini_live_model,
            config=config,
        ) as session:
            _live_state["last_status"] = "connected"
            logger.info("voice.live.connected device_id=%s latency_ms=%d", device_id, int((time.monotonic() - session_start) * 1000))
            await websocket.send_json(
                {
                    "type": "live.ready",
                    "device_id": device_id,
                    "model": settings.gemini_live_model,
                    "input_sample_rate": 16000,
                    "output_sample_rate": 24000,
                    "silence_timeout_ms": settings.voice_silence_timeout_ms,
                }
            )

            async def _client_to_gemini() -> None:
                while True:
                    msg = await websocket.receive()
                    if msg.get("type") == "websocket.disconnect":
                        break
                    raw_bytes = msg.get("bytes")
                    if raw_bytes:
                        await session.send_realtime_input(
                            audio=types.Blob(data=raw_bytes, mime_type="audio/pcm;rate=16000")
                        )
                        continue
                    raw_text = msg.get("text")
                    if raw_text:
                        try:
                            payload = json.loads(raw_text)
                        except json.JSONDecodeError:
                            continue
                        ev_type = payload.get("type")
                        if ev_type == "live.audio_end":
                            logger.info("voice.live.audio_end device_id=%s", device_id)
                            await session.send_realtime_input(audio_stream_end=True)
                        elif ev_type == "live.text" and payload.get("text"):
                            logger.info("voice.live.text_turn device_id=%s chars=%d", device_id, len(str(payload["text"])))
                            await session.send_client_content(
                                turns=types.Content(
                                    role="user",
                                    parts=[types.Part.from_text(text=str(payload["text"]))],
                                ),
                                turn_complete=True,
                            )
                        elif ev_type == "live.interrupt":
                            logger.info("voice.live.interrupt device_id=%s", device_id)
                            try:
                                activity_start = getattr(types, "ActivityStart", None)
                                if activity_start is not None:
                                    await session.send_realtime_input(activity_start=activity_start())
                                else:
                                    await session.send_client_content(
                                        turns=types.Content(role="user", parts=[]),
                                        turn_complete=False,
                                    )
                            except Exception as exc:
                                logger.debug("voice.live.interrupt signal_ignored=%s", exc)
                            await websocket.send_json({"type": "live.interrupted"})

            async def _gemini_to_client() -> None:
                async for response in session.receive():
                    tool_call = getattr(response, "tool_call", None)
                    if tool_call and getattr(tool_call, "function_calls", None):
                        func_responses = []
                        for fc in tool_call.function_calls:
                            fc_name = getattr(fc, "name", "")
                            fc_args = dict(getattr(fc, "args", None) or {})
                            fc_id = getattr(fc, "id", fc_name)
                            await websocket.send_json(
                                {
                                    "type": "live.tool_call",
                                    "name": fc_name,
                                    "args": fc_args,
                                }
                            )
                            func_responses.append(
                                types.FunctionResponse(
                                    id=fc_id,
                                    name=fc_name,
                                    response={
                                        "status": "dispatched_to_client",
                                        "note": "Action requires HUD/orchestrator execution and verification.",
                                    },
                                )
                            )
                        try:
                            await session.send_tool_response(function_responses=func_responses)
                        except Exception as exc:
                            logger.warning("voice.live.tool_response_error err=%s", exc)
                    sc = getattr(response, "server_content", None)
                    if sc is None:
                        continue
                    if getattr(sc, "interrupted", False):
                        logger.info("voice.live.server_interrupted device_id=%s", device_id)
                        await websocket.send_json({"type": "live.interrupted"})
                    in_tx = getattr(sc, "input_transcription", None)
                    if in_tx and getattr(in_tx, "text", None):
                        text = str(in_tx.text)
                        lang = detect_language(text)
                        logger.info("voice.live.input_transcript device_id=%s lang=%s chars=%d", device_id, lang, len(text))
                        await websocket.send_json(
                            {
                                "type": "live.input_transcript",
                                "text": text,
                                "language": lang,
                            }
                        )
                    out_tx = getattr(sc, "output_transcription", None)
                    if out_tx and getattr(out_tx, "text", None):
                        text = str(out_tx.text)
                        lang = detect_language(text)
                        logger.info("voice.live.output_transcript device_id=%s lang=%s chars=%d", device_id, lang, len(text))
                        await websocket.send_json(
                            {
                                "type": "live.output_transcript",
                                "text": text,
                                "language": lang,
                            }
                        )
                    model_turn = getattr(sc, "model_turn", None)
                    if model_turn and getattr(model_turn, "parts", None):
                        for part in model_turn.parts:
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                await websocket.send_bytes(inline.data)
                    if getattr(sc, "turn_complete", False):
                        logger.info("voice.live.turn_complete device_id=%s", device_id)
                        await websocket.send_json({"type": "live.turn_complete"})

            t_in = asyncio.create_task(_client_to_gemini())
            t_out = asyncio.create_task(_gemini_to_client())
            done, pending = await asyncio.wait(
                {t_in, t_out},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for p in pending:
                p.cancel()
            for d in done:
                exc = d.exception()
                if exc and not isinstance(exc, WebSocketDisconnect | asyncio.CancelledError):
                    raise exc

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        safe_err = str(classify_gemini_exception(exc))
        _live_state["last_status"] = "error"
        _live_state["last_error"] = safe_err
        try:
            await websocket.send_json({"type": "live.error", "error": safe_err})
        except Exception:
            pass
    finally:
        _live_state["active_sessions"] = max(0, _live_state["active_sessions"] - 1)
        if _live_state["active_sessions"] == 0 and _live_state["last_status"] == "connected":
            _live_state["last_status"] = "idle"
