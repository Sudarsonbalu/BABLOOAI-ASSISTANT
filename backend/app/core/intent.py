"""Multilingual intent detection, tool/action registry, and command planning."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.desktop_catalog import APPROVED_DESKTOP_TARGETS
from app.core.tamil_nlp import detect_language_mode, normalize_tamil_tanglish
from app.security.permissions import ACTION_ALLOWLIST


@dataclass
class CommandPlan:
    """Structured plan produced during the Understand -> Plan phase."""

    intent_type: str  # conversation | memory_write | memory_read | device_action | language_switch
    language: str
    action_name: str | None = None
    target_platform: str = "backend"
    parameters: dict[str, Any] = field(default_factory=dict)
    rationale: str = ""
    conversational_intent: str | None = None


def detect_language(text: str) -> str:
    """Detect Tamil script, Tanglish, Hindi, Arabic, Chinese, Spanish, French, or English."""
    lang, _, _ = detect_language_mode(text)
    return lang


def get_tool_registry_summary() -> list[dict[str, Any]]:
    """Expose the allowlisted tool/action registry for planning and UI inspection."""
    return [
        {
            "action_name": policy.action_name,
            "required_scope": policy.required_scope,
            "risk_level": policy.risk_level.value,
            "requires_confirmation": policy.requires_confirmation,
            "allowed_platforms": list(policy.allowed_platforms),
            "description": policy.description,
        }
        for policy in ACTION_ALLOWLIST.values()
    ]


def plan_command(text: str, *, default_target_platform: str = "windows") -> CommandPlan:
    """Parse user input (English, Tamil, Tanglish, mixed) into a structured CommandPlan."""
    cleaned = text.strip()
    lower = cleaned.lower()
    analysis = normalize_tamil_tanglish(cleaned)
    lang = analysis.detected_language
    norm = analysis.normalized_text

    # 0. Explicit language-switching command
    if analysis.language_switch_target is not None:
        return CommandPlan(
            intent_type="language_switch",
            language=analysis.language_switch_target,
            action_name=None,
            target_platform="backend",
            parameters={"target_language": analysis.language_switch_target},
            rationale=f"Switch preferred response language to '{analysis.language_switch_target}'.",
        )

    # 0.5. Explicit Autonomous Knowledge Learning / Updating commands
    update_match = re.match(
        r"^(?:babloo,?\s*)?(?:update\s+(?:your\s+)?knowledge\s+(?:about|on)|refresh\s+knowledge\s+(?:about|on))\s+(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if update_match:
        return CommandPlan(
            intent_type="knowledge_update",
            language=lang,
            action_name=None,
            target_platform="backend",
            parameters={"topic": update_match.group(1).strip(" .?!").strip()},
            rationale="User requested updating BABLOO's knowledge base on a topic.",
        )

    learn_match = re.match(
        r"^(?:babloo,?\s*)?(?:learn\s+(?:about|more\s+about)|research\s+(?:about)?)\s+(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if learn_match:
        return CommandPlan(
            intent_type="knowledge_learn",
            language=lang,
            action_name=None,
            target_platform="backend",
            parameters={"topic": learn_match.group(1).strip(" .?!").strip()},
            rationale="User requested BABLOO to autonomously learn and index a topic.",
        )

    # 1. Explicit memory / schedule recall (check before memory_write so "What do you remember..." is never misclassified)
    if any(k in lower for k in ("what do you remember", "recall memory", "search memory")) or (
        "schedule" in norm and ("tomorrow" in norm or "what" in norm)
    ):
        return CommandPlan(
            intent_type="memory_read",
            language=lang,
            action_name="memory.read",
            target_platform="backend",
            parameters={"query": cleaned},
            rationale="User requested searching stored memories or schedule.",
        )

    # 2. Explicit memory storage / reminders (English, Hindi, Tamil, Tanglish)
    if (
        lower.startswith(("remember ", "save memory ", "remember that "))
        or "याद रख" in lower
        or ("remember" in norm and ("tomorrow" in norm or "do" in norm or "my" in norm or "nyabagam" in lower or "ஞாபக" in lower or "நினைவு" in lower))
    ):
        content = re.sub(r"^(remember that|remember|save memory)\s+", "", cleaned, flags=re.IGNORECASE)
        return CommandPlan(
            intent_type="memory_write",
            language=lang,
            action_name="memory.write",
            target_platform="backend",
            parameters={"key": content[:48], "content": content},
            rationale="User requested storing a persistent memory or reminder.",
        )

    # 2.5. Live Information intents (Weather/AQI, Currency, World Time, News)
    is_non_weather_query = any(
        k in lower for k in ("cpu temperature", "gpu temperature", "why does rain", "how does rain")
    )
    weather_match = (
        None
        if is_non_weather_query
        else re.search(
            r"(?:weather|forecast|temperature|rain|air quality|aqi)\s+(?:in|at|for|of)?\s*([a-zA-Z0-9 ,.-]+)|^([a-zA-Z0-9 ,.-]+?)\s+(?:weather|forecast|aqi)$",
            lower,
        )
    )
    if not is_non_weather_query and (
        weather_match or any(k in lower for k in ("weather today", "weather tomorrow", "air quality", "aqi"))
    ):
        raw_loc = ((weather_match.group(1) or weather_match.group(2)) if weather_match else "").strip()
        raw_loc = re.sub(r"\b(?:today|tomorrow|now|please|babloo|right now|like)\b", "", raw_loc, flags=re.IGNORECASE).strip(" ,.?")
        return CommandPlan(
            intent_type="live_info",
            language=lang,
            action_name="live.weather",
            target_platform="backend",
            parameters={"location": raw_loc, "include_tomorrow": "tomorrow" in lower},
            rationale="Fetch real-time weather and air quality via Open-Meteo.",
        )

    fx_match = re.search(
        r"(?:convert\s+)?(\d+(?:\.\d+)?)\s*([a-zA-Z]{3})\s+(?:to|in|into)\s+([a-zA-Z]{3})\b",
        cleaned,
        flags=re.IGNORECASE,
    )
    if fx_match:
        return CommandPlan(
            intent_type="live_info",
            language=lang,
            action_name="live.currency",
            target_platform="backend",
            parameters={
                "amount": float(fx_match.group(1)),
                "from": fx_match.group(2).upper(),
                "to": fx_match.group(3).upper(),
            },
            rationale="Convert currency via Frankfurter live ECB rates.",
        )

    time_match = re.search(
        r"(?:what\s+is\s+the\s+|current\s+|what\s+)?time\s+(?:is\s+it\s+)?in\s+([a-zA-Z0-9_ /.-]+)[?.!]*$",
        lower,
    )
    if time_match:
        return CommandPlan(
            intent_type="live_info",
            language=lang,
            action_name="live.time",
            target_platform="backend",
            parameters={"location": time_match.group(1).strip()},
            rationale="Fetch current world time via WorldTimeAPI / zoneinfo.",
        )

    news_match = re.search(
        r"^(?:latest\s+|today'?s\s+|get\s+|show\s+)?news(?:\s+(?:about|on|for)\s+(.+)|\s+(.+))?$",
        lower,
    )
    if news_match:
        q = (news_match.group(1) or news_match.group(2) or "").strip()
        return CommandPlan(
            intent_type="live_info",
            language=lang,
            action_name="live.news",
            target_platform="backend",
            parameters={"query": q or "India technology"},
            rationale="Fetch real news headlines with links and dates.",
        )

    # 3. Notification reply (e.g., "Reply to Arun saying I will call him later")
    reply_match = re.match(
        r"^(?:babloo,?\s*)?reply\s+to\s+([a-zA-Z0-9 ._-]+?)\s+(?:saying|with|that)\s+(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if reply_match:
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.notification.reply",
            target_platform="android",
            parameters={
                "recipient": reply_match.group(1).strip(),
                "message": reply_match.group(2).strip(),
            },
            rationale="Prepare user-confirmed reply via official Android notification RemoteInput.",
        )

    # 4. Notifications list
    if any(k in lower for k in ("show my notifications", "read notifications", "my notifications")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.notification.list",
            target_platform="android",
            parameters={},
            rationale="List active notifications from NotificationIntelligence.",
        )

    # 5. Battery & Storage (actual device telemetry)
    mobile_target = default_target_platform if default_target_platform in ("android", "ios") else "android"
    if any(k in lower for k in ("battery percentage", "battery level", "my battery")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.battery.read",
            target_platform=mobile_target,
            parameters={},
            rationale="Read actual device battery percentage.",
        )
    if any(k in lower for k in ("phone storage", "storage space", "free storage")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.storage.read",
            target_platform=mobile_target,
            parameters={},
            rationale="Read actual device storage metrics.",
        )

    # 5.5 Screenshot capture (Windows)
    if any(
        k in lower
        for k in ("take a screenshot", "take screenshot", "screenshot", "capture screen")
    ) or any(k in cleaned for k in ("ஸ்கிரீன்ஷாட்", "സ്ക്രീൻഷോട്ട്", "స్క్రీన్ షాట్", "ಸ್ಕ್ರೀನ್‌ಶಾಟ್")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.screenshot",
            target_platform="windows",
            parameters={},
            rationale="Capture Windows desktop screenshot.",
        )

    # 6. Volume & Brightness & Media Controls
    vol_match = re.search(r"(?:set\s+)?volume\s+(?:to\s+)?(\d{1,3})\s*(?:percent|%)?", lower)
    if vol_match:
        level = max(0, min(100, int(vol_match.group(1))))
        if default_target_platform in ("windows", "web") and "phone" not in lower and "mobile" not in lower:
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.volume.set",
                target_platform="windows",
                parameters={"percent": level},
                rationale=f"Set Windows volume to {level}%.",
            )
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.volume.set",
            target_platform=default_target_platform,
            parameters={"percent": level},
            rationale=f"Set device volume to {level}%.",
        )
    if default_target_platform in ("windows", "web"):
        if any(k in lower for k in ("increase volume", "volume up", "louder")):
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.media.control",
                target_platform="windows",
                parameters={"command": "volume_up"},
                rationale="Increase Windows volume.",
            )
        if any(k in lower for k in ("decrease volume", "volume down", "lower volume")):
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.media.control",
                target_platform="windows",
                parameters={"command": "volume_down"},
                rationale="Decrease Windows volume.",
            )
        if lower.strip() in ("mute", "mute volume", "unmute", "unmute volume"):
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.media.control",
                target_platform="windows",
                parameters={"command": "mute"},
                rationale="Toggle Windows audio mute.",
            )
        if any(k in lower for k in ("pause music", "pause song", "pause video", "pause media")):
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.media.control",
                target_platform="windows",
                parameters={"command": "play_pause"},
                rationale="Pause/resume media playback on Windows.",
            )
        if any(k in lower for k in ("next song", "next track", "skip song")):
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.media.control",
                target_platform="windows",
                parameters={"command": "next"},
                rationale="Skip to next media track on Windows.",
            )
    if any(k in lower for k in ("increase brightness", "decrease brightness", "set brightness")):
        bright_match = re.search(r"(\d{1,3})\s*(?:percent|%)?", lower)
        delta_or_pct = int(bright_match.group(1)) if bright_match else (80 if "increase" in lower else 35)
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.brightness.set",
            target_platform=mobile_target,
            parameters={"percent": max(0, min(100, delta_or_pct))},
            rationale="Adjust screen brightness within OS-permitted limits.",
        )

    # 7. OS-restricted settings panels (Wi-Fi, Bluetooth, Mobile Data, Settings)
    if (
        any(
            k in lower
            for k in (
                "turn on wi-fi",
                "turn on wifi",
                "connect to my home wi-fi",
                "connect to my home wifi",
                "enable bluetooth",
                "mobile data",
                "open settings",
            )
        )
        or ("wifi" in norm and any(v in norm for v in ("on", "connect", "open", "do")))
        or ("bluetooth" in norm and any(v in norm for v in ("on", "open", "do")))
    ):
        panel = "settings"
        if "wifi" in norm or "wi-fi" in lower or "wifi" in lower:
            panel = "wifi"
        elif "bluetooth" in norm or "bluetooth" in lower:
            panel = "bluetooth"
        elif "mobile data" in lower:
            panel = "mobile_data"

        if default_target_platform in ("windows", "web") and "phone" not in norm and "mobile" not in norm:
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.app.launch",
                target_platform="windows",
                parameters={"app_name": "windows settings", "requested_panel": panel},
                rationale=f"Open Windows Settings for '{panel}' without bypassing OS security.",
            )
        target_plat = "android" if ("phone" in norm or "mobile" in norm or default_target_platform == "web") else default_target_platform
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="android.settings.open",
            target_platform=target_plat,
            parameters={"panel": panel},
            rationale=f"Open OS-supported '{panel}' settings panel without bypassing OS security.",
        )

    # 8. List installed apps
    if any(k in lower for k in ("installed applications", "installed apps", "list apps")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="mobile.app.list",
            target_platform=mobile_target,
            parameters={},
            rationale="List launchable installed applications.",
        )

    # 9. Window focus / switch application
    focus_match = re.match(
        r"^(?:hey\s+babloo,?\s*|babloo,?\s*)?(?:can\s+you\s+|please\s+)?(?:switch\s+to|focus)\s+([a-zA-Z0-9 ._-]+?)[.?!]*$",
        lower,
    )
    if focus_match:
        app_name = focus_match.group(1).strip()
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.window.focus",
            target_platform="windows",
            parameters={"app_name": app_name},
            rationale=f"Switch focus to Windows application '{app_name}'.",
        )

    # 10. App / Website launch (Android / iOS / Windows)
    cleaned_cmd = re.sub(r"[.?!]+$", "", lower).strip()
    cleaned_cmd = re.sub(
        r"^(?:hey\s+babloo,?\s*|babloo,?\s*)?(?:can\s+you\s+|could\s+you\s+|please\s+)*",
        "",
        cleaned_cmd,
    ).strip()

    is_compound_command = bool(
        re.search(r"\b(?:and|then|play|search|write|save|panni)\b", cleaned_cmd)
    )
    launch_match = (
        None
        if is_compound_command
        else re.match(
            r"^(?:open|launch|start)\s+([a-zA-Z0-9 ._-]+?)(?:\s+(?:on\s+windows|on\s+pc|in\s+browser|on\s+my\s+pc))?$",
            cleaned_cmd,
        )
    )
    close_match = re.match(
        r"^(?:close|quit|exit)\s+([a-zA-Z0-9 ._-]+?)(?:\s+(?:on\s+windows|on\s+pc|app))?$",
        cleaned_cmd,
    )
    if close_match:
        raw_close = close_match.group(1).strip()
        spec = APPROVED_DESKTOP_TARGETS.get(raw_close)
        if spec and spec.kind == "app":
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.app.close",
                target_platform="windows",
                parameters={"app_name": spec.canonical_name},
                rationale=f"Close allowlisted Windows app '{spec.display_name}'.",
            )
    tamil_launch_match = re.match(
        r"^([a-zA-Z0-9 ._-]+?)\s+(?:open\s+pannu|pannu\s+open)$",
        cleaned_cmd,
    )
    if launch_match or tamil_launch_match:
        raw_app = (launch_match or tamil_launch_match).group(1).strip()  # type: ignore[union-attr]
        spec = APPROVED_DESKTOP_TARGETS.get(raw_app)
        app_name = spec.canonical_name if spec else raw_app
        if default_target_platform == "android":
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="android.app.launch",
                target_platform="android",
                parameters={"app_name": app_name},
                rationale=f"Launch Android application '{app_name}' via AppLauncher.",
            )
        if default_target_platform == "ios":
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="ios.url.open",
                target_platform="ios",
                parameters={"app_name": app_name},
                rationale=f"Open iOS application '{app_name}' via supported URL scheme.",
            )
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.app.launch",
            target_platform="windows",
            parameters={"app_name": app_name},
            rationale=f"Launch Windows target '{app_name}'.",
        )

    # 10.5. Multilingual Tamil/Tanglish normalized app/file launch (skip compound commands)
    if "open" in norm and not is_compound_command:
        if "file" in norm and "file explorer" not in norm:
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="desktop.app.launch",
                target_platform="windows",
                parameters={"app_name": "file explorer"},
                rationale="Open Windows File Explorer from Tamil/Tanglish file command.",
            )
        for candidate in sorted(APPROVED_DESKTOP_TARGETS.keys(), key=len, reverse=True):
            if re.search(rf"\b{re.escape(candidate)}\b", norm):
                canonical = APPROVED_DESKTOP_TARGETS[candidate].canonical_name
                if default_target_platform == "android":
                    return CommandPlan(
                        intent_type="device_action",
                        language=lang,
                        action_name="android.app.launch",
                        target_platform="android",
                        parameters={"app_name": canonical},
                        rationale=f"Launch '{canonical}' on Android from normalized multilingual command.",
                    )
                return CommandPlan(
                    intent_type="device_action",
                    language=lang,
                    action_name="desktop.app.launch",
                    target_platform="windows",
                    parameters={"app_name": canonical},
                    rationale=f"Launch '{canonical}' from normalized multilingual command.",
                )

    # 11. System telemetry / battery query (low risk, English + Tamil + Tanglish)
    if (
        any(k in lower for k in ("cpu", "ram", "memory usage", "system status", "battery"))
        or "battery" in norm
    ):
        if "phone" in norm or "mobile" in norm or default_target_platform == "android":
            return CommandPlan(
                intent_type="device_action",
                language=lang,
                action_name="mobile.battery.read",
                target_platform="android",
                parameters={},
                rationale="Read actual mobile battery level.",
            )
        telemetry_platform = "windows" if default_target_platform == "web" else default_target_platform
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="system.telemetry.read",
            target_platform=telemetry_platform,
            parameters={},
            rationale="Read live device telemetry.",
        )

    # 5. Vision camera opt-in enable (high risk -> confirmation)
    if any(k in lower for k in ("enable vision", "start eye tracking", "enable camera tracking")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="vision.camera.enable",
            target_platform="windows",
            parameters={"mode": "presence_and_gaze"},
            rationale="Enable opt-in webcam face and eye tracking.",
        )

    # 6.5. Medium & High Risk intents (Install, Modify File, Delete File, PowerShell, Firewall, Finance)
    if re.match(r"^(?:install|winget install)\s+([a-zA-Z0-9 ._-]+)$", lower):
        pkg = re.sub(r"^(?:install|winget install)\s+", "", cleaned, flags=re.IGNORECASE).strip()
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.app.install",
            target_platform="windows",
            parameters={"package": pkg},
            rationale=f"Install approved package '{pkg}'.",
        )

    if re.match(r"^(?:create|modify|write)\s+file\s+(.+)$", lower):
        target = re.sub(r"^(?:create|modify|write)\s+file\s+", "", cleaned, flags=re.IGNORECASE).strip()
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.file.modify",
            target_platform="windows",
            parameters={"path": target},
            rationale=f"Create or modify user workspace file '{target}'.",
        )

    if re.match(r"^(?:delete|remove)\s+file\s+(.+)$", lower):
        target = re.sub(r"^(?:delete|remove)\s+file\s+", "", cleaned, flags=re.IGNORECASE).strip()
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.file.delete",
            target_platform="windows",
            parameters={"path": target},
            rationale=f"Delete file '{target}' (irreversible).",
        )

    if lower.startswith(("run powershell ", "powershell ")):
        cmd = re.sub(r"^(?:run powershell|powershell)\s+", "", cleaned, flags=re.IGNORECASE).strip()
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.powershell.run",
            target_platform="windows",
            parameters={"command": cmd},
            rationale="Execute PowerShell command under high-risk security gate.",
        )

    if any(k in lower for k in ("change firewall", "disable firewall", "firewall settings", "security settings")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="desktop.security.change",
            target_platform="windows",
            parameters={"setting": cleaned},
            rationale="Modify firewall or security configuration (irreversible).",
        )

    if any(k in lower for k in ("buy ", "purchase ", "pay ", "send money", "transfer money")):
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="finance.transaction",
            target_platform="backend",
            parameters={"description": cleaned},
            rationale="Financial transaction (always requires explicit confirmation).",
        )

    # 6. Process termination (critical risk -> confirmation)
    kill_match = re.match(r"^(?:kill|terminate|close process)\s+([a-zA-Z0-9 ._-]+)$", lower)
    if kill_match:
        return CommandPlan(
            intent_type="device_action",
            language=lang,
            action_name="system.process.terminate",
            target_platform="windows",
            parameters={"process_name": kill_match.group(1).strip()},
            rationale="Terminate a non-system Windows process.",
        )

    # 12. Default: conversational AI reasoning (with Tamil/Tanglish conversational intent tag)
    return CommandPlan(
        intent_type="conversation",
        language=lang,
        action_name=None,
        target_platform="backend",
        parameters={},
        rationale="General reasoning or informational query.",
        conversational_intent=analysis.conversational_intent,
    )
