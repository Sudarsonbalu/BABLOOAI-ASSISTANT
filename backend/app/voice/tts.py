"""Edge Neural TTS engine with automatic 6-language voice mapping and Tanglish segmentation."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any

import edge_tts


class TTSUnavailableError(RuntimeError):
    """Raised when Edge Neural TTS synthesis fails or a voice is unavailable."""


# Pleasant Indian Male Edge Neural voices per language / BCP-47 locale
EDGE_MALE_VOICES: dict[str, str] = {
    "ta": "ta-IN-ValluvarNeural",
    "ta-IN": "ta-IN-ValluvarNeural",
    "tanglish": "ta-IN-ValluvarNeural",
    "ml": "ml-IN-MidhunNeural",
    "ml-IN": "ml-IN-MidhunNeural",
    "te": "te-IN-MohanNeural",
    "te-IN": "te-IN-MohanNeural",
    "kn": "kn-IN-GaganNeural",
    "kn-IN": "kn-IN-GaganNeural",
    "hi": "hi-IN-MadhurNeural",
    "hi-IN": "hi-IN-MadhurNeural",
    "en": "en-IN-PrabhatNeural",
    "en-IN": "en-IN-PrabhatNeural",
}

NEURAL_MALE_VOICES = EDGE_MALE_VOICES

LANGUAGE_LOCALE_MAP: dict[str, str] = {
    "ta": "ta-IN",
    "ta-IN": "ta-IN",
    "tanglish": "ta-IN",
    "ml": "ml-IN",
    "ml-IN": "ml-IN",
    "te": "te-IN",
    "te-IN": "te-IN",
    "kn": "kn-IN",
    "kn-IN": "kn-IN",
    "hi": "hi-IN",
    "hi-IN": "hi-IN",
    "en": "en-IN",
    "en-IN": "en-IN",
}

SUPPORTED_BCP47_LABELS: dict[str, str] = {
    "ta-IN": "Tamil",
    "en-IN": "English (India)",
    "ml-IN": "Malayalam",
    "te-IN": "Telugu",
    "kn-IN": "Kannada",
    "hi-IN": "Hindi",
}

_TAMIL_SCRIPT_RE = re.compile(r"[\u0B80-\u0BFF]")
_TANGLISH_WORDS = {
    "vanakkam",
    "nanri",
    "nandri",
    "epdi",
    "eppadi",
    "irukku",
    "irukkeenga",
    "iruka",
    "enna",
    "pannu",
    "pannunga",
    "panna",
    "podu",
    "kudu",
    "kudunga",
    "sollu",
    "sollunga",
    "naan",
    "naanga",
    "neenga",
    "unga",
    "enakku",
    "unakku",
    "babloo",
    "paatu",
    "pattu",
    "paattu",
    "naalaikku",
    "innaikku",
    "ippo",
    "intha",
    "antha",
    "inga",
    "anga",
    "seri",
    "sari",
    "aama",
    "illa",
    "illai",
    "romba",
    "nalla",
    "kooda",
    "konjam",
    "theriyum",
    "theriyala",
    "puriyuthu",
    "puriyala",
    "venum",
    "vendaam",
    "machi",
    "da",
    "di",
}


@dataclass
class SynthesizedAudio:
    audio_bytes: bytes
    media_type: str
    voice_name: str
    provider: str
    locale: str
    segments: list[dict[str, str]] = field(default_factory=list)


def resolve_voice_for_language(language: str, preferred_voice: str | None = None) -> tuple[str, str]:
    """Return (bcp47_locale, edge_neural_voice_name) for supported Indian languages."""
    norm = (language or "en-IN").strip()
    locale = LANGUAGE_LOCALE_MAP.get(norm, norm if "-" in norm else "en-IN")
    voice = (
        preferred_voice
        or EDGE_MALE_VOICES.get(norm)
        or EDGE_MALE_VOICES.get(locale)
        or "en-IN-PrabhatNeural"
    )
    return locale, voice


def segment_tanglish_text(text: str) -> list[tuple[str, str, str]]:
    """
    Split mixed Tamil-English (Tanglish) text into contiguous (chunk_text, locale, voice)
    segments so Tamil/Tanglish words use ta-IN-ValluvarNeural and English words use en-IN-PrabhatNeural.
    """
    tokens = re.findall(r"\S+\s*", text)
    if not tokens:
        return [(text, "ta-IN", EDGE_MALE_VOICES["ta-IN"])]

    raw_tagged: list[tuple[str, str]] = []
    for tok in tokens:
        bare = re.sub(r"[^a-zA-Z\u0B80-\u0BFF]", "", tok).lower()
        if _TAMIL_SCRIPT_RE.search(tok) or bare in _TANGLISH_WORDS:
            raw_tagged.append((tok, "ta-IN"))
        else:
            raw_tagged.append((tok, "en-IN"))

    grouped: list[tuple[str, str, str]] = []
    for tok, loc in raw_tagged:
        voice = EDGE_MALE_VOICES[loc]
        if grouped and grouped[-1][1] == loc:
            prev_text, _, _ = grouped[-1]
            grouped[-1] = (prev_text + tok, loc, voice)
        else:
            grouped.append((tok, loc, voice))
    return grouped


async def _synthesize_edge_chunk(
    text: str,
    *,
    voice_name: str,
    rate_str: str,
) -> bytes:
    """Synthesize a single text chunk using Edge Neural TTS with timeout."""
    communicate = edge_tts.Communicate(text=text, voice=voice_name, rate=rate_str)
    chunks: list[bytes] = []

    async def _collect() -> None:
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                chunks.append(chunk["data"])

    try:
        await asyncio.wait_for(_collect(), timeout=20.0)
    except asyncio.TimeoutError as exc:
        raise TTSUnavailableError(f"Edge Neural TTS timed out for voice '{voice_name}'.") from exc
    audio_data = b"".join(chunks)
    if not audio_data:
        raise TTSUnavailableError(f"Edge Neural TTS returned empty audio for voice '{voice_name}'.")
    return audio_data


async def synthesize_speech(
    text: str,
    *,
    language: str = "en-IN",
    rate: float = 1.0,
    voice_override: str | None = None,
    use_cloud_override: bool | None = None,  # kept for backwards call compatibility; ignored
) -> SynthesizedAudio:
    """Synthesize speech exclusively via Edge Neural TTS with Tanglish segmentation."""
    _ = use_cloud_override
    cleaned = (text or "").strip()
    if not cleaned:
        raise TTSUnavailableError("Cannot synthesize empty text.")

    locale, primary_voice = resolve_voice_for_language(language, voice_override)
    pct = int(round((rate - 1.0) * 100))
    rate_str = f"{pct:+d}%"

    try:
        if language.lower() == "tanglish" and voice_override is None:
            segments = segment_tanglish_text(cleaned)
            # Coalesce only adjacent segments that share the SAME locale/voice so dual-voice switching is preserved
            if len(segments) > 6:
                coalesced: list[tuple[str, str, str]] = []
                for seg_text, seg_locale, seg_voice in segments:
                    if (
                        coalesced
                        and coalesced[-1][1] == seg_locale
                        and coalesced[-1][2] == seg_voice
                    ):
                        prev_t, prev_loc, prev_v = coalesced[-1]
                        coalesced[-1] = (f"{prev_t.rstrip()} {seg_text.strip()}", prev_loc, prev_v)
                    else:
                        coalesced.append((seg_text, seg_locale, seg_voice))
                segments = coalesced

            sem = asyncio.Semaphore(4)

            async def _synth_seg(idx: int, seg_text: str, seg_voice: str) -> tuple[int, bytes]:
                async with sem:
                    part = await _synthesize_edge_chunk(
                        seg_text.strip(),
                        voice_name=seg_voice,
                        rate_str=rate_str,
                    )
                    return idx, part

            results = await asyncio.gather(
                *[_synth_seg(i, st, sv) for i, (st, _, sv) in enumerate(segments)]
            )
            results.sort(key=lambda item: item[0])
            audio_parts = [part for _, part in results]
            seg_meta = [
                {"locale": seg_locale, "voice": seg_voice, "text": seg_text.strip()}
                for seg_text, seg_locale, seg_voice in segments
            ]
            combined = b"".join(audio_parts)
            return SynthesizedAudio(
                audio_bytes=combined,
                media_type="audio/mpeg",
                voice_name=primary_voice,
                provider="edge_tts",
                locale=locale,
                segments=seg_meta,
            )

        audio_data = await _synthesize_edge_chunk(
            cleaned,
            voice_name=primary_voice,
            rate_str=rate_str,
        )
        return SynthesizedAudio(
            audio_bytes=audio_data,
            media_type="audio/mpeg",
            voice_name=primary_voice,
            provider="edge_tts",
            locale=locale,
            segments=[{"locale": locale, "voice": primary_voice, "text": cleaned}],
        )
    except TTSUnavailableError:
        raise
    except Exception as exc:
        raise TTSUnavailableError(
            f"Edge Neural TTS connection failed for '{locale}' ({primary_voice}): {exc}"
        ) from exc


def get_tts_capabilities() -> dict[str, Any]:
    """Return Edge Neural TTS capabilities and voice mapping for all supported languages."""
    supported_languages: dict[str, Any] = {}
    for code, label in SUPPORTED_BCP47_LABELS.items():
        supported_languages[code] = {
            "label": label,
            "bcp47": code,
            "voice": EDGE_MALE_VOICES[code],
            "status": "edge_neural_ready",
        }
    supported_languages["tanglish"] = {
        "label": "Tanglish (Tamil + English)",
        "bcp47": "ta-IN",
        "voice": "ta-IN-ValluvarNeural + en-IN-PrabhatNeural",
        "status": "edge_neural_ready",
    }

    return {
        "active_provider": "edge_tts",
        "engine": "Edge Neural TTS",
        "mode": "automatic",
        "prefer_male": True,
        "supported_languages": supported_languages,
    }
