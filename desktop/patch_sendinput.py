from pathlib import Path
import shutil
import ctypes

p = Path("babloo_desktop/executor.py")
s = p.read_text(encoding="utf-8")

start = s.find("def _send_unicode_text(value: str) -> bool:")
end = s.find("\ndef _focus_window_by_title", start)

if start < 0 or end < 0:
    raise SystemExit("Typing helper not found. No changes made.")

backup = p.with_name("executor.py.before_sendinput_fix.bak")
if not backup.exists():
    shutil.copy2(p, backup)

new_func = r'''def _send_unicode_text(value: str) -> bool:
    """Send Unicode text using the correctly sized Windows INPUT structure."""
    if not value or not hasattr(ctypes, "windll"):
        return False

    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class INPUTUNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", INPUTUNION),
        ]

    user32 = ctypes.windll.user32
    user32.SendInput.argtypes = [
        wintypes.UINT,
        ctypes.POINTER(INPUT),
        ctypes.c_int,
    ]
    user32.SendInput.restype = wintypes.UINT

    encoded = value.encode("utf-16-le")

    for offset in range(0, len(encoded), 2):
        unit = int.from_bytes(encoded[offset:offset + 2], "little")
        events = (INPUT * 2)()

        events[0].type = 1
        events[0].union.ki = KEYBDINPUT(0, unit, 0x0004, 0, 0)

        events[1].type = 1
        events[1].union.ki = KEYBDINPUT(0, unit, 0x0004 | 0x0002, 0, 0)

        sent = user32.SendInput(2, events, ctypes.sizeof(INPUT))
        if sent != 2:
            return False

    return True
'''

s = s[:start] + new_func + s[end:]
p.write_text(s, encoding="utf-8")

print("PATCH APPLIED")
print("Backup:", backup)
