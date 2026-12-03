"""Automated tests for 5-language + Tanglish voice assistant (ta-IN, ml-IN, te-IN, kn-IN, en-IN)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.intent import detect_language, plan_command
from app.voice.tts import EDGE_MALE_VOICES, SynthesizedAudio, resolve_voice_for_language
from tests.conftest import pair_device


@pytest.mark.parametrize(
    "text,expected_lang,expected_locale,expected_voice",
    [
        ("வணக்கம் பாப்லூ", "ta", "ta-IN", "ta-IN-ValluvarNeural"),
        ("നമസ്കാരം ബാബ്ലൂ", "ml", "ml-IN", "ml-IN-MidhunNeural"),
        ("నమస్కారం బాబ్లూ", "te", "te-IN", "te-IN-MohanNeural"),
        ("ನಮಸ್ಕಾರ ಬಾಬ್ಲూ".replace("ూ", "ು"), "kn", "kn-IN", "kn-IN-GaganNeural"),
        ("Hello BABLOO", "en", "en-IN", "en-IN-PrabhatNeural"),
        ("Vanakkam Babloo", "tanglish", "ta-IN", "ta-IN-ValluvarNeural"),
    ],
)
def test_5_languages_detection_and_male_voice_mapping(
    text: str,
    expected_lang: str,
    expected_locale: str,
    expected_voice: str,
) -> None:
    detected = detect_language(text)
    assert detected == expected_lang
    locale, voice = resolve_voice_for_language(detected)
    assert locale == expected_locale
    assert voice == expected_voice
    assert EDGE_MALE_VOICES[expected_locale] == expected_voice


def test_5_languages_greetings_switching_and_context_retention(client: TestClient) -> None:
    web = pair_device(client, device_name="Web HUD", platform="web", scopes=["command:execute", "device:read"])
    headers = {"Authorization": f"Bearer {web['access_token']}"}
    sid = "multilingual-session-1"

    # 1. Tamil
    r_ta = client.post("/api/v1/commands", json={"text": "வணக்கம் பாப்லூ", "session_id": sid}, headers=headers).json()
    assert r_ta["language"] == "ta"
    assert "வணக்கம்" in r_ta["reply_text"]

    # 2. Malayalam
    r_ml = client.post("/api/v1/commands", json={"text": "നമസ്കാരം", "session_id": sid}, headers=headers).json()
    assert r_ml["language"] == "ml"
    assert "നമസ്കാരം" in r_ml["reply_text"]

    # 3. Telugu
    r_te = client.post("/api/v1/commands", json={"text": "నమస్కారం", "session_id": sid}, headers=headers).json()
    assert r_te["language"] == "te"
    assert "నమస్కారం" in r_te["reply_text"]

    # 4. Kannada
    r_kn = client.post("/api/v1/commands", json={"text": "ನಮಸ್ಕಾರ", "session_id": sid}, headers=headers).json()
    assert r_kn["language"] == "kn"
    assert "ನಮಸ್ಕಾರ" in r_kn["reply_text"]

    # 5. Switch to Malayalam via command
    sw = client.post("/api/v1/commands", json={"text": "മലയാളത്തിൽ സംസാരിക്കൂ", "session_id": sid}, headers=headers).json()
    assert sw["language"] == "ml"
    assert "മലയാളത്തിൽ" in sw["reply_text"]

    # Verify plan_command handles South Indian app launches and Tanglish phone-la WiFi
    assert plan_command("YouTube തുറക്കൂ", default_target_platform="web").action_name == "desktop.app.launch"
    p_wifi = plan_command("Babloo, en phone-la WiFi connect pannu.", default_target_platform="web")
    assert p_wifi.language == "tanglish"
    assert p_wifi.action_name == "android.settings.open"
    assert p_wifi.target_platform == "android"
    assert p_wifi.parameters["panel"] == "wifi"


def test_voice_status_and_strict_edge_tts_policy(client: TestClient) -> None:
    status_resp = client.get("/api/v1/voice/status")
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["tts"]["active_provider"] == "edge_tts"
    assert body["tts"]["mode"] == "automatic"
    for key in ("ta-IN", "ml-IN", "te-IN", "kn-IN", "en-IN", "tanglish"):
        assert key in body["tts"]["supported_languages"]

    web = pair_device(client, device_name="Web HUD", platform="web", scopes=["command:execute"])
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    # Edge TTS connection failure MUST return 503 with meaningful error (never silent fallback)
    with patch(
        "app.voice.tts._synthesize_edge_chunk",
        new=AsyncMock(side_effect=RuntimeError("Edge connection timeout")),
    ):
        fail_resp = client.post(
            "/api/v1/voice/speak",
            json={"text": "வணக்கம்", "language": "ta-IN"},
            headers=headers,
        )
    assert fail_resp.status_code == 503
    assert "Edge Neural TTS connection failed" in fail_resp.json()["detail"]

    # With Edge Neural TTS, all 6 languages synthesize audio/mpeg with the expected voice
    for lang, expected_voice in [
        ("ta-IN", "ta-IN-ValluvarNeural"),
        ("en-IN", "en-IN-PrabhatNeural"),
        ("ml-IN", "ml-IN-MidhunNeural"),
        ("te-IN", "te-IN-MohanNeural"),
        ("kn-IN", "kn-IN-GaganNeural"),
        ("tanglish", "ta-IN-ValluvarNeural"),
    ]:
        with patch("app.voice.tts._synthesize_edge_chunk", new=AsyncMock(return_value=b"EDGE_MP3")):
            ok_resp = client.post(
                "/api/v1/voice/speak",
                json={"text": "Vanakkam! WiFi connect pannu", "language": lang},
                headers=headers,
            )
        assert ok_resp.status_code == 200
        assert ok_resp.headers["content-type"] == "audio/mpeg"
        assert ok_resp.headers["X-Babloo-Voice"] == expected_voice
        assert ok_resp.headers["X-Babloo-Voice-Provider"] == "edge_tts"


def test_tanglish_language_aware_segmentation() -> None:
    from app.voice.tts import segment_tanglish_text

    segments = segment_tanglish_text("Vanakkam Babloo, connect WiFi ippo")
    locales = [loc for _, loc, _ in segments]
    assert "ta-IN" in locales
    assert "en-IN" in locales


def test_stt_endpoint_honest_when_faster_whisper_missing(client: TestClient) -> None:
    web = pair_device(client, device_name="Web HUD", platform="web", scopes=["command:execute"])
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    resp = client.post(
        "/api/v1/voice/transcribe",
        files={"file": ("test.webm", b"dummy-audio", "audio/webm")},
        data={"language": "auto"},
        headers=headers,
    )
    assert resp.status_code == 503
    assert "faster-whisper" in resp.json()["detail"]


def test_gemini_live_vad_config_prevents_premature_cutoff():
    from app.voice.gemini_live import build_live_connect_config

    cfg = build_live_connect_config()
    rt = getattr(cfg, "realtime_input_config", None)
    assert rt is not None
    aad = getattr(rt, "automatic_activity_detection", None)
    assert aad is not None
    assert aad.disabled is False
    assert aad.silence_duration_ms >= 1500
    assert aad.prefix_padding_ms >= 200


@pytest.mark.asyncio
async def test_gemini_chat_retries_transient_network_error(monkeypatch):
    from app.config import Settings
    from app.core.gemini_brain import GeminiProvider

    settings = Settings(gemini_enabled=True, gemini_api_key="dummy-test-key", gemini_max_retries=1)
    provider = GeminiProvider(settings)

    calls = {"n": 0}

    class _FakeResp:
        text = "Vanakkam! Epdi irukkeenga?"

    class _FakeModels:
        async def generate_content(self, **_kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("transient timeout")
            return _FakeResp()

    class _FakeAio:
        models = _FakeModels()

    class _FakeClient:
        aio = _FakeAio()

    monkeypatch.setattr(provider, "_get_client", lambda: _FakeClient())
    res = await provider.chat([{"role": "user", "content": "Vanakkam"}])
    assert calls["n"] == 2
    assert res["text"] == "Vanakkam! Epdi irukkeenga?"
