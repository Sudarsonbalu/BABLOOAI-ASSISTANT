"""Multilingual intelligent task planner for BABLOO Phase 4 Autonomous Agent."""

from __future__ import annotations

import re
from typing import Any

from app.agent.state import AgentStep
from app.core.intent import detect_language, plan_command
from app.db.models.entities import new_id

_MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]")
_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")

_APP_ALIASES: dict[str, str] = {
    "google chrome": "chrome",
    "chrome": "chrome",
    "microsoft edge": "edge",
    "edge": "edge",
    "notepad": "notepad",
    "calculator": "calculator",
    "calc": "calculator",
    "vs code": "vscode",
    "vscode": "vscode",
    "visual studio code": "vscode",
    "file explorer": "file explorer",
    "explorer": "file explorer",
    "youtube": "youtube",
    "google": "google",
    "github": "github",
    "gmail": "gmail",
    "windows settings": "windows settings",
    "settings": "windows settings",
    "terminal": "terminal",
    "powershell": "powershell",
    "cmd": "cmd",
    "paint": "paint",
}

_MEDIA_PLAY_WORDS = (
    "play",
    "song",
    "songs",
    "music",
    "melody",
    "paatu",
    "pattu",
    "paattu",
    "podu",
    "keka",
    "kelu",
    "பாட்டு",
    "பாடல்",
    "இசை",
    "പാട്ട്",
    "పాట",
    "ಹಾಡು",
)

_GENERIC_MEDIA_STOPWORDS = {
    "a",
    "an",
    "the",
    "in",
    "on",
    "for",
    "to",
    "of",
    "from",
    "with",
    "ah",
    "la",
    "play",
    "song",
    "songs",
    "music",
    "video",
    "videos",
    "youtube",
    "yt",
    "pannu",
    "podu",
    "kudu",
    "panna",
    "tamil",
    "malayalam",
    "telugu",
    "kannada",
    "hindi",
    "english",
    "please",
    "babloo",
}

_OPEN_VERBS = (
    "open",
    "launch",
    "start",
    "run",
    "show",
    "pannu",
    "kudu",
    "podu",
    "திற",
    "തുറക്കുക",
    "తెరువు",
    "ತೆರೆಯಿರಿ",
)

_CLAUSE_SPLIT_RE = re.compile(
    r"\s*(?:,\s*and\s+then\s+|,\s*then\s+|,\s*and\s+|\s+and\s+then\s+|\s+then\s+|\s+and\s+(?=(?:save|create|open|launch|search|delete|write|copy|read|play|pause|close|minimize|maximize|check|get)\b)|\s*;\s*|\s*,\s*|\s+மற்றும்\s+|\s+அப்புறம்\s+|\s+பிறகு\s+|\s+pinne\s+|\s+taruvata\s+|\s+nantara\s+)\s*",
    flags=re.IGNORECASE,
)


def detect_multilingual_code(text: str) -> str:
    """Detect English, Tamil, Tanglish, Malayalam, Telugu, or Kannada."""
    if _MALAYALAM_RE.search(text):
        return "ml-IN"
    if _TELUGU_RE.search(text):
        return "te-IN"
    if _KANNADA_RE.search(text):
        return "kn-IN"
    detected = detect_language(text)
    if detected == "ta":
        return "ta-IN"
    if detected == "tanglish":
        return "tanglish"
    if detected == "en":
        return "en-IN"
    return detected or "en-IN"


def _slugify(value: str, default: str = "babloo_notes") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return (slug[:40] or default)


def _extract_app_name(text: str) -> str | None:
    lower = text.lower()
    for alias, canonical in sorted(_APP_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            return canonical
    return None


def _extract_search_query(text: str) -> str | None:
    patterns = [
        r"(?:search(?:\s+the\s+web)?\s+for|search\s+for|search|google|look\s+up)\s+(.+)",
        r"(.+?)\s+(?:தேடு|பற்றி\s+தேடு|search\s+pannu|thedi\s+kudu)",
    ]
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            query = match.group(1).strip(" .\"'")
            if query:
                return query
    return None


def _extract_file_path(text: str, default_name: str = "babloo_document.txt") -> str:
    path_match = re.search(
        r"([A-Za-z]:\\[^\s\"']+\.[A-Za-z0-9]{1,8}|[A-Za-z0-9_./-]+\.(?:txt|md|json|csv|log))",
        text,
    )
    if path_match:
        return path_match.group(1)
    return f"Documents/{default_name}"


def _make_step(
    index: int,
    title: str,
    action_name: str,
    parameters: dict[str, Any],
    *,
    depends_on: list[int] | None = None,
    idempotent: bool = True,
) -> AgentStep:
    return AgentStep(
        step_id=new_id("step"),
        index=index,
        title=title,
        action_name=action_name,
        parameters=parameters,
        depends_on=depends_on or [],
        idempotent=idempotent,
    )


def _extract_media_query(text: str) -> tuple[str, bool]:
    """Extract a clean YouTube/media search query and whether it names a specific song."""
    cleaned = re.sub(
        r"\b(?:on\s+youtube|in\s+youtube|from\s+youtube|youtube\s+la|youtube\s+ah|youtube)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:search\s+for|search|play|pannu|podu|kudu|please|babloo)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b(?:in|on|for|a|the)\b", " ", cleaned, flags=re.IGNORECASE)
    tokens = [tok for tok in re.split(r"\s+", cleaned.strip(" .\"'")) if tok]

    # Preserve language hint at end if e.g. "radhima tamil" -> "radhima tamil song"
    raw_lower_tokens = {t.lower() for t in re.split(r"\s+", text.strip()) if t}
    named_tokens = [
        t for t in tokens if t.lower() not in _GENERIC_MEDIA_STOPWORDS
    ]
    is_named = len(named_tokens) > 0

    query = " ".join(tokens).strip()
    if not query:
        for lang_word in ("tamil", "malayalam", "telugu", "kannada", "hindi"):
            if lang_word in raw_lower_tokens:
                query = f"{lang_word} songs"
                break
        if not query:
            query = "music"
    elif "song" not in query.lower() and "melody" not in query.lower() and "music" not in query.lower():
        query = f"{query} song" if is_named else f"{query} songs"

    return query, is_named


def _plan_single_clause(
    clause: str,
    index: int,
    *,
    prev_step_index: int | None,
    last_search_query: str | None,
) -> tuple[AgentStep | None, str | None]:
    """Map one natural-language clause to an AgentStep and optional search query."""
    cleaned = clause.strip()
    lower = cleaned.lower()

    # 1. Save results / create document or file
    if any(
        kw in lower
        for kw in (
            "save useful results",
            "save results",
            "save in a document",
            "save to a document",
            "save to document",
            "create file",
            "create a file",
            "create document",
            "write file",
            "make a file",
            "file create",
            "document save",
        )
    ) or any(kw in cleaned for kw in ("சேமி", "பைல் உருவாக்கு", "ഡോക്യുമെന്റ്", "ఫైల్", "ಫೈಲ್")):
        slug = _slugify(last_search_query or "notes")
        target_path = _extract_file_path(cleaned, default_name=f"{slug}_results.txt")
        content_match = re.search(r"(?:with\s+content|containing|content)\s+[\"'](.+?)[\"']", cleaned, re.IGNORECASE)
        if content_match:
            content = content_match.group(1)
        elif prev_step_index is not None and last_search_query:
            content = "{{last_search_summary}}"
        else:
            content = f"BABLOO Agent Document\nCreated from request: {cleaned}\n"

        depends = [prev_step_index] if (prev_step_index is not None and last_search_query) else []
        step = _make_step(
            index,
            f"Save document ({target_path})",
            "desktop.file.modify",
            {"path": target_path, "content": content, "overwrite": True},
            depends_on=depends,
            idempotent=True,
        )
        return step, last_search_query

    # 2. Folder creation
    if any(kw in lower for kw in ("create folder", "make folder", "new folder", "folder create")) or any(
        kw in cleaned for kw in ("கோப்புறை", "ഫോൾഡർ", "ఫోల్డర్", "ಫೋಲ್ಡರ್")
    ):
        folder_match = re.search(
            r"(?:folder|directory)\s+(?:named|called)?\s*[\"']?([A-Za-z0-9_./\\ -]+)[\"']?",
            cleaned,
            flags=re.IGNORECASE,
        )
        folder_name = folder_match.group(1).strip() if folder_match else "BablooWorkspace"
        return (
            _make_step(
                index,
                f"Create folder ({folder_name})",
                "desktop.folder.create",
                {"path": f"Documents/{folder_name}"},
            ),
            last_search_query,
        )

    # 3. File deletion (high-risk)
    if any(kw in lower for kw in ("delete file", "remove file", "erase file")):
        target_path = _extract_file_path(cleaned, default_name="target.txt")
        return (
            _make_step(
                index,
                f"Delete file ({target_path})",
                "desktop.file.delete",
                {"path": target_path},
                idempotent=False,
            ),
            last_search_query,
        )

    # 4. YouTube / Media search & play (English, Tamil, Tanglish, Malayalam, Telugu, Kannada)
    is_youtube_search = "youtube" in lower and any(
        kw in lower for kw in ("search", "find", "look up", "தேடு", "തിരയുക")
    )
    is_media_request = any(kw in lower for kw in _MEDIA_PLAY_WORDS) or any(
        kw in cleaned for kw in _MEDIA_PLAY_WORDS
    )
    if is_youtube_search:
        query, _ = _extract_media_query(cleaned)
        return (
            _make_step(
                index,
                f"Search YouTube for '{query}'",
                "desktop.youtube.search",
                {"query": query},
                depends_on=[prev_step_index] if prev_step_index is not None else [],
            ),
            query,
        )

    if is_media_request and not any(kw in lower for kw in ("pause", "next track", "previous track", "mute", "volume")):
        query, is_named = _extract_media_query(cleaned)
        # Note: multi-step expansion is handled in plan_agent_task; emit marker or single step here
        return (
            _make_step(
                index,
                f"Search YouTube for '{query}'",
                "desktop.youtube.search",
                {"query": query, "_play_named": is_named},
                depends_on=[prev_step_index] if prev_step_index is not None else [],
            ),
            query,
        )

    # 4b. Browser search
    if any(kw in lower for kw in ("search for", "search ", "google ", "look up ")) or any(
        kw in cleaned for kw in ("தேடு", "തിരയുക", "వెతుకు", "ಹುಡುಕು")
    ):
        query = _extract_search_query(cleaned) or cleaned
        return (
            _make_step(
                index,
                f"Search web for '{query}'",
                "desktop.browser.search",
                {"query": query, "open_browser": True},
                depends_on=[prev_step_index] if prev_step_index is not None else [],
            ),
            query,
        )

    # 5. Clipboard read/write
    if "clipboard" in lower:
        if any(kw in lower for kw in ("read", "get", "what", "show")):
            return (
                _make_step(index, "Read clipboard", "desktop.clipboard.read", {}),
                last_search_query,
            )
        text_match = re.search(r"(?:copy|write|set)\s+[\"'](.+?)[\"']", cleaned, re.IGNORECASE)
        clip_text = text_match.group(1) if text_match else cleaned
        return (
            _make_step(
                index,
                "Write to clipboard",
                "desktop.clipboard.write",
                {"text": clip_text},
            ),
            last_search_query,
        )

    # 6. Media controls
    if any(kw in lower for kw in ("play music", "pause music", "pause media", "next track", "previous track", "play/pause")):
        op = "play_pause"
        if "next" in lower:
            op = "next"
        elif "previous" in lower or "prev" in lower:
            op = "previous"
        elif "stop" in lower:
            op = "stop"
        return (
            _make_step(index, f"Media control ({op})", "desktop.media.control", {"command": op}),
            last_search_query,
        )

    # 7. App launch check (including multilingual open verbs)
    app_name = _extract_app_name(cleaned)
    if app_name and any(kw in lower or kw in cleaned for kw in _OPEN_VERBS):
        return (
            _make_step(
                index,
                f"Launch {app_name}",
                "desktop.app.launch",
                {"app_name": app_name},
            ),
            last_search_query,
        )

    # 8. Delegate to existing multilingual CommandPlan
    legacy_plan = plan_command(cleaned, default_target_platform="windows")
    if legacy_plan.intent_type == "device_action" and legacy_plan.action_name:
        return (
            _make_step(
                index,
                legacy_plan.rationale or f"Execute {legacy_plan.action_name}",
                legacy_plan.action_name,
                dict(legacy_plan.parameters),
            ),
            last_search_query,
        )
    if legacy_plan.intent_type in {"memory_write", "memory_read"} and legacy_plan.action_name:
        return (
            _make_step(
                index,
                legacy_plan.rationale or f"Execute {legacy_plan.action_name}",
                legacy_plan.action_name,
                dict(legacy_plan.parameters),
            ),
            last_search_query,
        )

    return None, last_search_query


def plan_agent_task(goal: str) -> tuple[str, list[AgentStep]]:
    """Break a natural-language goal into ordered executable AgentStep items."""
    cleaned = (goal or "").strip()
    language = detect_multilingual_code(cleaned)
    if not cleaned:
        return language, []

    # Explicit Notepad text-entry commands: open -> focus -> type.
    combined = re.search(
        r"\b(?:open|launch|start)\s+(?:notepad|notepoo|notepad\.exe)"
        r"\s*(?:,?\s+and(?:\s+then)?\s+|\s+then\s+)"
        r"(?:type|write|enter)\s+(?P<text>.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    direct = re.search(
        r"\b(?:type|write|enter)\s+(?P<text>.+?)"
        r"\s+(?:in|into|on)\s+(?:notepad|notepoo|notepad\.exe)\s*$",
        cleaned,
        flags=re.IGNORECASE,
    )

    text_match = combined or direct
    if text_match:
        text_value = text_match.group("text").strip().strip('"').strip("'")
        if text_value:
            launch = _make_step(
                0, "Open Notepad", "desktop.app.launch",
                {"app_name": "notepad"},
            )
            focus = _make_step(
                1, "Focus Notepad", "desktop.window.focus",
                {"app_name": "notepad"},
                depends_on=[0],
            )
            typing = _make_step(
                2, "Type text in Notepad", "desktop.type_text",
                {"app_name": "notepad", "text": text_value},
                depends_on=[1],
                idempotent=False,
            )
            return language, [launch, focus, typing]

    clauses = [part.strip() for part in _CLAUSE_SPLIT_RE.split(cleaned) if part.strip()]
    if not clauses:
        clauses = [cleaned]

    steps: list[AgentStep] = []
    last_search_query: str | None = None

    for clause in clauses:
        prev_idx = steps[-1].index if steps else None
        step, last_search_query = _plan_single_clause(
            clause,
            len(steps),
            prev_step_index=prev_idx,
            last_search_query=last_search_query,
        )
        if step is not None:
            if step.action_name == "desktop.youtube.search":
                is_named = bool(step.parameters.pop("_play_named", False))
                query = str(step.parameters.get("query") or "")
                # Ensure YouTube is opened first if not already launched in a prior step
                already_opened_yt = any(
                    s.action_name == "desktop.app.launch" and s.parameters.get("app_name") == "youtube"
                    for s in steps
                )
                if not already_opened_yt:
                    yt_open = _make_step(
                        len(steps),
                        "Open YouTube in browser",
                        "desktop.app.launch",
                        {"app_name": "youtube"},
                    )
                    steps.append(yt_open)
                    step.index = len(steps)
                    step.depends_on = [yt_open.index]
                steps.append(step)
                if is_named:
                    steps.append(
                        _make_step(
                            len(steps),
                            f"Play matched YouTube video for '{query}'",
                            "desktop.youtube.play",
                            {
                                "query": query,
                                "video_id": "{{last_youtube_video_id}}",
                                "video_title": "{{last_youtube_video_title}}",
                            },
                            depends_on=[step.index],
                        )
                    )
            else:
                steps.append(step)

    # Zero-step deterministic fallback: never silently return 0 steps if a known app/action exists
    if not steps:
        app_name = _extract_app_name(cleaned)
        if app_name:
            steps.append(
                _make_step(0, f"Launch {app_name}", "desktop.app.launch", {"app_name": app_name})
            )

    return language, steps


def classify_intent(text: str) -> str:
    """Classify natural-language input into structured Phase 4 intent categories."""
    cleaned = (text or "").strip()
    lower = cleaned.lower()
    if not cleaned:
        return "general.conversation"

    if "file explorer" in lower or ("file" in lower and any(v in lower or v in cleaned for v in _OPEN_VERBS)):
        return "file.explorer.open"
    if "youtube" in lower and any(kw in lower for kw in ("search", "find", "look up", "தேடு", "തിരയുക")):
        return "media.search"
    if any(kw in lower or kw in cleaned for kw in _MEDIA_PLAY_WORDS) and not any(
        kw in lower for kw in ("pause", "next track", "previous track", "mute", "volume")
    ):
        return "media.play"
    if any(kw in lower for kw in ("search for", "search ", "google ", "look up ")) or any(
        kw in cleaned for kw in ("தேடு", "തിരയുക", "వెతుకు", "ಹುಡುಕು")
    ):
        return "browser.search"
    if any(kw in lower for kw in ("create folder", "make folder", "new folder", "create file", "create a file", "save results", "save useful results", "save in a document", "save to document")):
        return "filesystem.write"
    if _extract_app_name(cleaned) is not None and any(kw in lower or kw in cleaned for kw in _OPEN_VERBS):
        return "app.launch"
    legacy = plan_command(cleaned, default_target_platform="windows")
    if legacy.intent_type == "device_action":
        return "system.control"
    return "general.conversation"


def diagnose_unplanned_command(text: str) -> str:
    """Return a clear diagnostic message when zero executable steps can be planned."""
    intent = classify_intent(text)
    if intent == "general.conversation":
        return (
            f"Classified as '{intent}': no desktop tool execution required. "
            "Use BABLOO AI Chat/Voice for conversational responses, or specify an app, YouTube/web search, file, or system action."
        )
    return (
        f"Intent '{intent}' was detected for '{text.strip()}', but no matching allowlisted tool "
        "could be mapped. Supported tools: desktop.app.launch, desktop.youtube.search, desktop.youtube.play, "
        "desktop.browser.search, desktop.files.*, desktop.media.control, system.telemetry.read."
    )


async def plan_agent_task_with_gemini(goal: str) -> tuple[str, list[AgentStep]]:
    """Plan structured BABLOO tool steps via Gemini Function Calling, with Ollama LLMRouter failover."""
    import json
    from app.core.providers import get_llm_router

    language, deterministic_steps = plan_agent_task(goal)
    if deterministic_steps:
        # Fast path: deterministic planner already mapped the request without unnecessary LLM latency
        return language, deterministic_steps

    router = get_llm_router()
    calls: list[dict[str, Any]] = []
    # Skip Gemini if already in quota/rate-limit cooldown
    use_gemini = router.gemini.enabled and router.gemini_cooldown_until <= __import__("time").monotonic()
    if use_gemini:
        try:
            calls = await router.gemini._gemini.plan_agent_tools(goal, language=language)
        except Exception as exc:
            router._record_gemini_failure(exc)
            calls = []

    if not calls:
        # Automatic failover to centralized LLMRouter (Ollama qwen2.5:3b) for structured tool planning
        prompt = (
            "Convert this user command into a JSON array of tool calls using ONLY these tools:\n"
            '- open_application(app_name: "youtube"|"chrome"|"notepad"|"calculator"|"vscode"|"edge"|"paint"|"terminal"|"windows settings")\n'
            "- open_file_explorer()\n"
            "- search_web(query)\n"
            "- search_youtube(query, auto_play_named_song: bool)\n"
            '- play_media(command: "play_pause"|"next"|"previous"|"volume_up"|"volume_down"|"mute")\n'
            "- create_folder(path)\n"
            "- read_system_telemetry()\n"
            f'Return ONLY valid JSON array like [{{"name":"open_application","args":{{"app_name":"notepad"}}}}] or [] if conversational.\n'
            f"User command ({language}): {goal}"
        )
        try:
            llm_res = await router.generate(
                [
                    {"role": "system", "content": "You are BABLOO tool planner. Output ONLY valid JSON array."},
                    {"role": "user", "content": prompt},
                ]
            )
            match = re.search(r"\[.*\]", llm_res.text or "", re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list):
                    calls = [c for c in parsed if isinstance(c, dict) and c.get("name")]
        except Exception:
            calls = []

    if not calls:
        return language, []

    steps: list[AgentStep] = []
    for call in calls:
        name = call.get("name", "")
        args = call.get("args") or {}
        idx = len(steps)
        if name == "open_application":
            app = str(args.get("app_name", "")).strip().lower()
            if app:
                steps.append(_make_step(idx, f"Launch {app}", "desktop.app.launch", {"app_name": app}))
        elif name == "open_file_explorer":
            steps.append(_make_step(idx, "Open File Explorer", "desktop.app.launch", {"app_name": "file explorer"}))
        elif name == "search_web":
            q = str(args.get("query", "")).strip()
            if q:
                steps.append(_make_step(idx, f"Search web for '{q}'", "desktop.browser.search", {"query": q, "open_browser": True}))
        elif name == "search_youtube":
            q = str(args.get("query", "")).strip()
            if q:
                yt_open = _make_step(idx, "Open YouTube in browser", "desktop.app.launch", {"app_name": "youtube"})
                steps.append(yt_open)
                yt_search = _make_step(len(steps), f"Search YouTube for '{q}'", "desktop.youtube.search", {"query": q}, depends_on=[yt_open.index])
                steps.append(yt_search)
                if args.get("auto_play_named_song"):
                    steps.append(
                        _make_step(
                            len(steps),
                            f"Play matched YouTube video for '{q}'",
                            "desktop.youtube.play",
                            {"query": q, "video_id": "{{last_youtube_video_id}}", "video_title": "{{last_youtube_video_title}}"},
                            depends_on=[yt_search.index],
                        )
                    )
        elif name == "play_media":
            cmd = str(args.get("command", "play_pause")).strip().lower()
            steps.append(_make_step(idx, f"Media control ({cmd})", "desktop.media.control", {"command": cmd}))
        elif name == "create_folder":
            path = str(args.get("path", "Documents/BablooFolder")).strip()
            steps.append(_make_step(idx, f"Create folder ({path})", "desktop.folder.create", {"path": path}))
        elif name == "read_system_telemetry":
            steps.append(_make_step(idx, "Read system telemetry", "system.telemetry.read", {}))

    return language, steps
