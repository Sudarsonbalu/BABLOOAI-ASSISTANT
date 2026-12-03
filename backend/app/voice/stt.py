"""Multilingual Speech Recognition (STT) service: faster-whisper (offline) + Gemini audio fallback."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.core.intent import detect_language

logger = logging.getLogger("babloo.voice.stt")
_WHISPER_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}


def _get_whisper_model(model_size: str, device: str = "cpu", compute_type: str = "int8") -> Any:
    key = (model_size, device, compute_type)
    model = _WHISPER_MODEL_CACHE.get(key)
    if model is None:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        _WHISPER_MODEL_CACHE[key] = model
    return model


class STTUnavailableError(RuntimeError):
    """Raised when no multilingual STT engine is available."""


@dataclass
class TranscriptionResult:
    text: str
    language: str
    confidence: float
    provider: str


def is_faster_whisper_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def is_gemini_stt_available() -> bool:
    settings = get_settings()
    return bool(settings.gemini_enabled and (settings.gemini_api_key or "").strip())


def get_stt_capabilities() -> dict[str, Any]:
    settings = get_settings()
    installed = is_faster_whisper_installed()
    gemini_stt = is_gemini_stt_available()
    return {
        "faster_whisper_installed": installed,
        "gemini_stt_available": gemini_stt,
        "auto_multilingual_supported": installed or gemini_stt,
        "model_size": settings.stt_model_size,
        "supported_languages": ["en", "ta", "tanglish", "ml", "te", "kn", "hi"],
        "note": (
            "Offline faster-whisper STT ready with VAD."
            if installed
            else (
                "Gemini multimodal multilingual STT ready for automatic language detection."
                if gemini_stt
                else "Install 'faster-whisper' or configure GEMINI_API_KEY for multilingual STT."
            )
        ),
    }


def _infer_mime_type(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return {
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
        ".wav": "audio/wav",
        ".mp3": "audio/mp3",
        ".m4a": "audio/mp4",
        ".mp4": "audio/mp4",
    }.get(ext, "audio/webm")


def _transcribe_audio_with_gemini_sync(
    audio_bytes: bytes,
    *,
    filename: str = "audio.webm",
    language_hint: str | None = None,
) -> TranscriptionResult:
    from google import genai
    from google.genai import types

    settings = get_settings()
    if not settings.gemini_api_key:
        raise STTUnavailableError("GEMINI_API_KEY is not configured for Gemini STT.")

    client = genai.Client(api_key=settings.gemini_api_key)
    mime_type = _infer_mime_type(filename)
    hint_note = (
        f"Language hint from user: {language_hint}."
        if language_hint and language_hint != "auto"
        else "Automatically detect the spoken language."
    )
    prompt = (
        "Transcribe this user voice audio verbatim in the exact language spoken. "
        "Do NOT translate. Preserve native script when spoken in Tamil (தமிழ்), Malayalam (മലയാളം), "
        "Telugu (తెలుగు), Kannada (ಕನ್ನಡ), or Hindi (हिन्दी). If the user speaks Tamil words mixed with English "
        "in Latin/Tanglish, transcribe naturally and set language to 'tanglish'. "
        f"{hint_note} "
        "Return ONLY valid JSON with keys: "
        '{"text": "<verbatim transcript or empty string if silence>", '
        '"language": "<one of: en, ta, tanglish, ml, te, kn, hi>", '
        '"confidence": <float 0.0-1.0>}.'
    )

    from app.core.providers import get_llm_router

    router = get_llm_router()
    if time.monotonic() < router.gemini_cooldown_until:
        raise STTUnavailableError("Gemini STT is temporarily in cooldown after quota/rate-limit error.")

    try:
        resp = client.models.generate_content(
            model=settings.gemini_text_model,
            contents=[
                prompt,
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            ],
        )
    except Exception as exc:
        from app.core.gemini_brain import classify_gemini_exception

        router._record_gemini_failure(classify_gemini_exception(exc))
        raise STTUnavailableError(
            f"Offline STT 'faster-whisper' is not installed and Gemini audio transcription failed: {str(exc)[:160]}"
        ) from exc
    raw = (resp.text or "").strip()
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    text = ""
    lang = "en"
    conf = 0.85
    if match:
        try:
            parsed = json.loads(match.group(0))
            text = str(parsed.get("text") or "").strip()
            lang = str(parsed.get("language") or "").strip().lower()
            conf = float(parsed.get("confidence") or 0.85)
        except (json.JSONDecodeError, ValueError, TypeError):
            text = raw
    else:
        text = raw

    if text and lang not in {"en", "ta", "tanglish", "ml", "te", "kn", "hi"}:
        lang = detect_language(text)
    elif text and lang == "en":
        # Refine with central detector in case Tanglish/Indic script was transcribed
        lang = detect_language(text)

    return TranscriptionResult(
        text=text,
        language=lang or "en",
        confidence=max(0.0, min(1.0, conf)),
        provider="gemini_multimodal_stt",
    )


async def transcribe_audio_smart(
    audio_bytes: bytes,
    *,
    filename: str = "audio.webm",
    language_hint: str | None = None,
) -> TranscriptionResult:
    """Transcribe audio using faster-whisper if installed, else Gemini multimodal STT."""
    if is_faster_whisper_installed():
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    transcribe_audio_bytes,
                    audio_bytes,
                    filename=filename,
                    language_hint=language_hint,
                ),
                timeout=30.0,
            )
        except Exception as exc:
            logger.warning("faster-whisper failed (%s); falling back to Gemini STT if available.", exc)
            if not is_gemini_stt_available():
                raise
    if is_gemini_stt_available():
        return await asyncio.wait_for(
            asyncio.to_thread(
                _transcribe_audio_with_gemini_sync,
                audio_bytes,
                filename=filename,
                language_hint=language_hint,
            ),
            timeout=25.0,
        )
    raise STTUnavailableError(
        "No multilingual STT engine is available. Install 'faster-whisper' or configure GEMINI_API_KEY."
    )


def transcribe_audio_bytes(
    audio_bytes: bytes,
    *,
    filename: str = "audio.webm",
    language_hint: str | None = None,
) -> TranscriptionResult:
    """Transcribe multilingual audio using faster-whisper with VAD."""
    if not is_faster_whisper_installed():
        raise STTUnavailableError(
            "Offline STT engine 'faster-whisper' is not installed on the backend. "
            "Install it with: pip install faster-whisper"
        )

    settings = get_settings()
    suffix = Path(filename).suffix or ".webm"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = Path(tmp.name)

    try:
        model = _get_whisper_model(settings.stt_model_size, device="cpu", compute_type="int8")
        lang_arg = None if not language_hint or language_hint == "auto" else language_hint.split("-")[0]
        segments, info = model.transcribe(
            str(tmp_path),
            language=lang_arg,
            vad_filter=True,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        detected_lang = getattr(info, "language", lang_arg or "en")
        if text and detected_lang == "en":
            detected_lang = detect_language(text)
        return TranscriptionResult(
            text=text,
            language=detected_lang,
            confidence=float(getattr(info, "language_probability", 0.0)),
            provider="faster_whisper",
        )
    finally:
        tmp_path.unlink(missing_ok=True)
