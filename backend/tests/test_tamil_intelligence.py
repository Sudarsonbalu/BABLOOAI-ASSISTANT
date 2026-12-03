"""52-command Tamil, Spoken Tamil, Tanglish & Mixed evaluation suite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.intent import plan_command
from tests.conftest import pair_device

# 52 realistic commands across 12 categories:
# (text, expected_lang, expected_intent_type, expected_action_name, expected_target_substr)
EVAL_DATASET: list[tuple[str, str, str, str | None, str | None]] = [
    # 1. Greetings (4)
    ("வணக்கம் பாப்லூ", "ta", "conversation", None, None),
    ("வணக்கம் BABLOO!", "ta", "conversation", None, None),
    ("Vanakkam Babloo", "tanglish", "conversation", None, None),
    ("Hello BABLOO", "en", "conversation", None, None),
    # 2. General conversation / status (4)
    ("என்ன பண்ற?", "ta", "conversation", None, None),
    ("என்ன பண்றீங்க?", "ta", "conversation", None, None),
    ("Enna panra Babloo?", "tanglish", "conversation", None, None),
    ("எனக்கு என்ன உதவி பண்ணுவ?", "ta", "conversation", None, None),
    # 3. Questions / Explain (4)
    ("Explain machine learning எனக்கு புரியுற மாதிரி", "ta", "conversation", None, None),
    ("இப்போ என்ன time?", "ta", "conversation", None, None),
    ("Ippo enna time?", "tanglish", "conversation", None, None),
    ("Python epdi padikkalam?", "tanglish", "conversation", None, None),
    # 4. App launching (10)
    ("யூடியூப் ஓபன் பண்ணு", "ta", "device_action", "desktop.app.launch", "youtube"),
    ("யூடியூப் திற", "ta", "device_action", "desktop.app.launch", "youtube"),
    ("YouTube open பண்ணு", "ta", "device_action", "desktop.app.launch", "youtube"),
    ("Youtube open pannu", "tanglish", "device_action", "desktop.app.launch", "youtube"),
    ("எனக்கு YouTube open பண்ணி கொடு", "ta", "device_action", "desktop.app.launch", "youtube"),
    ("Open YouTube", "en", "device_action", "desktop.app.launch", "youtube"),
    ("கால்குலேட்டர் திற", "ta", "device_action", "desktop.app.launch", "calculator"),
    ("Calculator open pannu", "tanglish", "device_action", "desktop.app.launch", "calculator"),
    ("நோட்பேட் ஓபன் பண்ணு", "ta", "device_action", "desktop.app.launch", "notepad"),
    ("Chrome open pannu", "tanglish", "device_action", "desktop.app.launch", "chrome"),
    # 5. System settings (4)
    ("செட்டிங்ஸ் ஓபன் பண்ணு", "ta", "device_action", "desktop.app.launch", "windows settings"),
    ("Settings open pannu", "tanglish", "device_action", "desktop.app.launch", "windows settings"),
    ("அமைப்புகள் திற", "ta", "device_action", "desktop.app.launch", "windows settings"),
    ("Open Windows Settings", "en", "device_action", "desktop.app.launch", "windows settings"),
    # 6. WiFi & Bluetooth (5)
    ("வைஃபை ஆன் பண்ணு", "ta", "device_action", "desktop.app.launch", "windows settings"),
    ("WiFi on pannu", "tanglish", "device_action", "desktop.app.launch", "windows settings"),
    ("WiFi connect பண்ணு", "ta", "device_action", "desktop.app.launch", "windows settings"),
    ("Turn on WiFi", "en", "device_action", "desktop.app.launch", "windows settings"),
    ("ப்ளூடூத் ஆன் பண்ணு", "ta", "device_action", "desktop.app.launch", "windows settings"),
    # 7. Battery (4)
    ("என் laptop battery எவ்வளவு இருக்கு?", "ta", "device_action", "system.telemetry.read", None),
    ("Laptop battery evlo irukku?", "tanglish", "device_action", "system.telemetry.read", None),
    ("En phone battery evlo irukku?", "tanglish", "device_action", "mobile.battery.read", None),
    ("பேட்டரி லெவல் சொல்லு", "ta", "device_action", "system.telemetry.read", None),
    # 8. File operations (4)
    ("இந்த file open பண்ணு", "ta", "device_action", "desktop.app.launch", "file explorer"),
    ("File explorer open pannu", "tanglish", "device_action", "desktop.app.launch", "file explorer"),
    ("கோப்பு திற", "ta", "device_action", "desktop.app.launch", "file explorer"),
    ("Open File Explorer", "en", "device_action", "desktop.app.launch", "file explorer"),
    # 9. Memory (4)
    ("Remember my favorite color is cyan", "en", "memory_write", "memory.write", None),
    ("Remember that I speak Tamil", "en", "memory_write", "memory.write", None),
    ("What do you remember about Tamil?", "en", "memory_read", "memory.read", None),
    ("Search memory for cyan", "en", "memory_read", "memory.read", None),
    # 10. Reminders / Schedule (4)
    ("நாளைக்கு என்ன செய்யணும் ஞாபகப்படுத்து", "ta", "memory_write", "memory.write", None),
    ("Naalaikku meeting nyabagapaduthu", "tanglish", "memory_write", "memory.write", None),
    ("நாளைக்கு என்ன schedule?", "ta", "memory_read", "memory.read", None),
    ("Naalaikku enna schedule?", "tanglish", "memory_read", "memory.read", None),
    # 11. Device status (3)
    ("Check CPU usage", "en", "device_action", "system.telemetry.read", None),
    ("Check RAM memory usage", "en", "device_action", "system.telemetry.read", None),
    ("System status சொல்லு", "ta", "device_action", "system.telemetry.read", None),
    # 12. Language switching (2)
    ("தமிழில் பேசு", "ta", "language_switch", None, "ta"),
    ("Speak in English", "en", "language_switch", None, "en"),
]


@pytest.mark.parametrize(
    "text,exp_lang,exp_intent,exp_action,exp_target",
    EVAL_DATASET,
)
def test_52_command_tamil_tanglish_eval(
    text: str,
    exp_lang: str,
    exp_intent: str,
    exp_action: str | None,
    exp_target: str | None,
) -> None:
    plan = plan_command(text, default_target_platform="web")
    assert plan.language == exp_lang, f"Language mismatch for '{text}'"
    assert plan.intent_type == exp_intent, f"Intent mismatch for '{text}'"
    assert plan.action_name == exp_action, f"Action mismatch for '{text}'"
    if exp_target is not None:
        if exp_intent == "language_switch":
            assert plan.parameters.get("target_language") == exp_target
        else:
            assert plan.parameters.get("app_name") == exp_target


def test_final_acceptance_tamil_commands_api(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "device:manage", "memory:read", "memory:write", "desktop:control"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}
    client.put("/api/v1/security/autonomy", json={"mode": "supervised"}, headers=headers)

    # 1. Greeting in Tamil
    r1 = client.post("/api/v1/commands", json={"text": "வணக்கம் பாப்லூ"}, headers=headers).json()
    assert r1["language"] == "ta"
    assert "வணக்கம்" in r1["reply_text"]
    assert r1["action_executed"] is False

    # 2. Status chat in Tamil
    r2 = client.post("/api/v1/commands", json={"text": "என்ன பண்ற?"}, headers=headers).json()
    assert "காத்திருக்கிறேன்" in r2["reply_text"]

    # 3. YouTube open in mixed Tamil -> requires confirmation in natural Tamil, never fakes execution
    r3 = client.post(
        "/api/v1/commands",
        json={"text": "எனக்கு YouTube open பண்ணி கொடு"},
        headers=headers,
    ).json()
    assert r3["status"] == "awaiting_confirmation"
    assert r3["requires_confirmation"] is True
    assert r3["action_executed"] is False
    assert "திறக்கத் தயாராக" in r3["reply_text"]

    # 4. Language switch command persists for session
    r5 = client.post(
        "/api/v1/commands",
        json={"text": "தமிழ்ல பதில் சொல்லு", "session_id": "ta-session"},
        headers=headers,
    ).json()
    assert r5["language"] == "ta"
    assert "தமிழில்" in r5["reply_text"]

    # 5. Reminder in Tamil -> verified memory write
    r8 = client.post(
        "/api/v1/commands",
        json={"text": "நாளைக்கு என்ன செய்யணும் ஞாபகப்படுத்து"},
        headers=headers,
    ).json()
    assert r8["verified"] is True
    assert r8["action_executed"] is True


def test_tamil_capability_and_wellbeing_no_gibberish(client: TestClient) -> None:
    web = pair_device(
        client,
        device_name="Web HUD",
        platform="web",
        scopes=["command:execute", "device:read", "desktop:control"],
    )
    headers = {"Authorization": f"Bearer {web['access_token']}"}

    c1 = client.post("/api/v1/commands", json={"text": "Can you speak Tamil?"}, headers=headers).json()
    assert c1["language"] == "ta"
    assert c1["reply_text"] == "ஆம், என்னால் தமிழில் பேச முடியும்! நீங்கள் தமிழிலேயே என்னிடம் பேசலாம்."

    c2 = client.post("/api/v1/commands", json={"text": "தமிழில் பேச முடியுமா?"}, headers=headers).json()
    assert c2["language"] == "ta"
    assert c2["reply_text"] == "ஆம், என்னால் தமிழில் பேச முடியும்! நீங்கள் தமிழிலேயே என்னிடம் பேசலாம்."

    c3 = client.post("/api/v1/commands", json={"text": "Unakku Tamil theriyuma?"}, headers=headers).json()
    assert c3["language"] == "tanglish"
    assert "Tamil theriyum" in c3["reply_text"]

    c4 = client.post("/api/v1/commands", json={"text": "இன்று எப்படி இருக்கிறது?"}, headers=headers).json()
    assert c4["language"] == "ta"
    assert "நன்றாக இருக்கிறேன்" in c4["reply_text"]
