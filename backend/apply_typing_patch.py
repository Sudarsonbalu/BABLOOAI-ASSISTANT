from pathlib import Path
import shutil

backend = Path.cwd()
planner = backend / "app" / "agent" / "planner.py"
permissions = backend / "app" / "security" / "permissions.py"
executor = backend.parent / "desktop" / "babloo_desktop" / "executor.py"

files = [planner, permissions, executor]
for f in files:
    if not f.exists():
        raise FileNotFoundError(f"File not found: {f}")

# Backups first
for f in files:
    backup = f.with_suffix(f.suffix + ".typing.bak")
    shutil.copy2(f, backup)
    print("Backup:", backup)

# 1. Register typing permission
s = permissions.read_text(encoding="utf-8")
anchor = '    "desktop.window.focus": ActionPolicy('
addition = '''    "desktop.type_text": ActionPolicy(
        action_name="desktop.type_text",
        required_scope="desktop:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Type user-provided text into a specifically requested Windows application.",
    ),
'''
if '"desktop.type_text": ActionPolicy(' not in s:
    if s.count(anchor) != 1:
        raise RuntimeError("Permission insertion point not unique.")
    s = s.replace(anchor, addition + anchor, 1)
    permissions.write_text(s, encoding="utf-8")
    print("Added desktop.type_text permission.")
else:
    print("Typing permission already exists.")

# 2. Add Windows Unicode typing to desktop executor
s = executor.read_text(encoding="utf-8")

branch_anchor = '    if action_name == "desktop.window.focus":'
branch = '''    if action_name == "desktop.type_text":
        text_to_type = str(parameters.get("text", ""))
        app_name = str(parameters.get("app_name", "")).strip().lower()

        if not text_to_type.strip():
            return {
                "executed": False,
                "verified": False,
                "message": "No text was provided to type.",
            }

        if len(text_to_type) > 5000:
            return {
                "executed": False,
                "verified": False,
                "message": "Text is too long. Maximum length is 5000 characters.",
            }

        if not app_name:
            return {
                "executed": False,
                "verified": False,
                "message": "A target application is required.",
            }

        if not _focus_window_by_title(app_name):
            return {
                "executed": False,
                "verified": False,
                "message": f"Could not find or focus the '{app_name}' window. Text was not typed.",
            }

        time.sleep(0.3)
        typed = _send_unicode_text(text_to_type)

        return {
            "executed": typed,
            "verified": typed,
            "message": (
                f"Typed text into {app_name}."
                if typed else "Windows did not accept the keyboard input."
            ),
            "evidence": {
                "app_name": app_name,
                "character_count": len(text_to_type),
            },
        }

'''
if 'if action_name == "desktop.type_text":' not in s:
    if s.count(branch_anchor) != 1:
        raise RuntimeError("Executor action insertion point not unique.")
    s = s.replace(branch_anchor, branch + branch_anchor, 1)

helper_anchor = 'def _focus_window_by_title(query: str) -> bool:'
helper = '''def _send_unicode_text(value: str) -> bool:
    """Send Unicode text through the Windows keyboard input API."""
    if not value or not hasattr(ctypes, "windll"):
        return False

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort),
            ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.c_void_p),
        ]

    class INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", ctypes.c_ulong),
            ("union", INPUTUNION),
        ]

    user32 = ctypes.windll.user32
    encoded = value.encode("utf-16-le")

    for offset in range(0, len(encoded), 2):
        unit = int.from_bytes(encoded[offset:offset + 2], "little")
        events = (INPUT * 2)()

        events[0].type = 1  # INPUT_KEYBOARD
        events[0].union.ki = KEYBDINPUT(0, unit, 0x0004, 0, None)

        events[1].type = 1
        events[1].union.ki = KEYBDINPUT(0, unit, 0x0004 | 0x0002, 0, None)

        sent = user32.SendInput(2, events, ctypes.sizeof(INPUT))
        if sent != 2:
            return False

    return True


'''
if "def _send_unicode_text(value: str)" not in s:
    if s.count(helper_anchor) != 1:
        raise RuntimeError("Executor helper insertion point not unique.")
    s = s.replace(helper_anchor, helper + helper_anchor, 1)

executor.write_text(s, encoding="utf-8")
print("Added Windows Unicode typing executor.")

# 3. Add deterministic Notepad open-and-type planning
s = planner.read_text(encoding="utf-8")
planner_anchor = '''    if not cleaned:
        return language, []

    clauses = [part.strip() for part in _CLAUSE_SPLIT_RE.split(cleaned) if part.strip()]
'''

planner_patch = '''    if not cleaned:
        return language, []

    # Explicit Notepad text-entry commands: open -> focus -> type.
    combined = re.search(
        r"\\\\b(?:open|launch|start)\\\\s+(?:notepad|notepoo|notepad\\\\.exe)"
        r"\\\\s*(?:,?\\\\s+and(?:\\\\s+then)?\\\\s+|\\\\s+then\\\\s+)"
        r"(?:type|write|enter)\\\\s+(?P<text>.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    direct = re.search(
        r"\\\\b(?:type|write|enter)\\\\s+(?P<text>.+?)"
        r"\\\\s+(?:in|into|on)\\\\s+(?:notepad|notepoo|notepad\\\\.exe)\\\\s*$",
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
'''

if '"desktop.type_text"' not in s:
    if s.count(planner_anchor) != 1:
        raise RuntimeError("Planner insertion point not unique.")
    s = s.replace(planner_anchor, planner_patch, 1)
    planner.write_text(s, encoding="utf-8")
    print("Added Notepad text-entry planner.")
else:
    print("Planner typing action already appears to exist.")

print("\\nPATCH COMPLETE")
