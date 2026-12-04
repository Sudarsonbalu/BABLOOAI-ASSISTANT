"""Safe, allowlisted Windows Desktop action executor (never executes arbitrary shell commands)."""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import webbrowser
from typing import Any
from pathlib import Path

import httpx
import psutil

from babloo_desktop.filesystem import (
    _is_sensitive_path,
    delete_path,
    get_approved_roots,
    list_directory,
    make_directory,
    open_path_with_shell,
    search_filesystem,
)

SAFE_USER_ROOTS = (
    Path.home() / "Documents",
    Path.home() / "Downloads" / "BABLOO",
    Path.home() / "Desktop",
)


def _resolve_safe_user_path(raw_path: str) -> Path | None:
    """Resolve a user file path and ensure it stays inside permitted user directories."""
    if not raw_path.strip():
        return None
    candidate = Path(raw_path.strip())
    if not candidate.is_absolute():
        candidate = (Path.home() / "Documents" / candidate).resolve()
    else:
        candidate = candidate.resolve()
    for root in SAFE_USER_ROOTS:
        try:
            candidate.relative_to(root.resolve())
            if _is_sensitive_path(candidate):
                return None
            return candidate
        except ValueError:
            continue
    return None

# Explicit allowlist of validated HTTPS websites (opened in user's default browser)
ALLOWED_WEBSITES: dict[str, tuple[str, str]] = {
    "youtube": ("YouTube", "https://www.youtube.com"),
    "google": ("Google", "https://www.google.com"),
    "github": ("GitHub", "https://github.com"),
    "gmail": ("Gmail", "https://mail.google.com"),
}

# Explicit allowlist of approved Windows applications (no arbitrary paths or LLM CLI args)
ALLOWED_APPS: dict[str, tuple[str, list[str]]] = {
    "calculator": ("Calculator", ["calc.exe"]),
    "notepad": ("Notepad", ["notepad.exe"]),
    "file explorer": ("File Explorer", ["explorer.exe"]),
    "chrome": ("Google Chrome", ["chrome.exe"]),
    "edge": ("Microsoft Edge", ["msedge.exe"]),
    "vscode": ("Visual Studio Code", ["code.cmd"]),
    "paint": ("Paint", ["mspaint.exe"]),
    "terminal": ("Windows Terminal", ["wt.exe"]),
    "cmd": ("Command Prompt", ["cmd.exe"]),
    "powershell": ("Windows PowerShell", ["powershell.exe"]),
}

ALLOWED_URIS: dict[str, tuple[str, str]] = {
    "windows settings": ("Windows Settings", "ms-settings:"),
}


def _launch_chrome() -> tuple[bool, str]:
    candidates = [
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            proc = subprocess.Popen([path], shell=False)
            return True, f"Google Chrome launched (PID {proc.pid})."
    return False, "Google Chrome executable not found on this Windows system."


def _launch_vscode() -> tuple[bool, str, int | None]:
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(local_app, "Programs", "Microsoft VS Code", "Code.exe") if local_app else "",
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        r"C:\Program Files (x86)\Microsoft VS Code\Code.exe",
        shutil.which("Code.exe"),
        shutil.which("code"),
        shutil.which("code.cmd"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                proc = subprocess.Popen([path], shell=False)
            except OSError as exc:
                return False, f"Failed to launch Visual Studio Code: {exc}", None
            time.sleep(0.25)
            rc = proc.poll()
            if isinstance(rc, int) and rc != 0:
                return False, f"Visual Studio Code exited immediately with code {rc}.", None
            return True, f"Visual Studio Code opened successfully (PID {proc.pid}).", proc.pid
    return False, "Visual Studio Code executable not found on this Windows system.", None


def execute_desktop_action(action_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Execute an allowlisted Windows Desktop action and return verified evidence."""
    if action_name == "desktop.app.launch":
        raw = str(parameters.get("app_name", "")).strip().lower()

        if raw in ALLOWED_WEBSITES:
            display, url = ALLOWED_WEBSITES[raw]
            opened = webbrowser.open(url, new=2)
            return {
                "executed": opened,
                "verified": opened,
                "message": f"{display} opened successfully." if opened else f"Failed to open {display} in default browser.",
                "evidence": {"target": url, "kind": "url", "display_name": display},
            }

        if raw in ALLOWED_URIS:
            display, uri = ALLOWED_URIS[raw]
            os.startfile(uri)  # noqa: S606 - strictly allowlisted ms-settings: URI
            return {
                "executed": True,
                "verified": True,
                "message": f"{display} opened successfully.",
                "evidence": {"target": uri, "kind": "uri", "display_name": display},
            }

        if raw == "chrome":
            ok, msg = _launch_chrome()
            return {
                "executed": ok,
                "verified": ok,
                "message": "Google Chrome opened successfully." if ok else msg,
                "evidence": {"app": "chrome"},
            }

        if raw in ("vscode", "vs code", "visual studio code"):
            ok, msg, pid = _launch_vscode()
            return {
                "executed": ok,
                "verified": ok,
                "message": msg,
                "evidence": {"app": "vscode", "pid": pid, "display_name": "Visual Studio Code"},
            }

        if raw in ALLOWED_APPS:
            display, cmd = ALLOWED_APPS[raw]
            exe_path = shutil.which(cmd[0]) or cmd[0]
            try:
                proc = subprocess.Popen([exe_path], shell=False)
            except OSError as exc:
                return {
                    "executed": False,
                    "verified": False,
                    "message": f"Failed to launch {display}: {exc}",
                }
            time.sleep(0.15)
            rc = proc.poll()
            if isinstance(rc, int) and rc != 0:
                return {
                    "executed": False,
                    "verified": False,
                    "message": f"{display} exited immediately with code {rc}.",
                    "evidence": {"app": raw, "pid": proc.pid, "returncode": rc},
                }
            return {
                "executed": True,
                "verified": proc.pid > 0,
                "message": f"{display} opened successfully.",
                "evidence": {"app": raw, "pid": proc.pid, "display_name": display},
            }

        return {
            "executed": False,
            "verified": False,
            "message": f"Application '{raw}' is not in the approved Windows allowlist.",
        }

    if action_name == "desktop.app.close":
        raw = str(parameters.get("app_name", "")).strip().lower()
        if raw not in ALLOWED_APPS:
            return {
                "executed": False,
                "verified": False,
                "message": f"Application '{raw}' is not in the approved Windows close allowlist.",
            }
        display, cmd = ALLOWED_APPS[raw]
        exe_name = Path(cmd[0]).name.lower()
        closed_pids: list[int] = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname == exe_name or (raw == "calculator" and "calculator" in pname):
                    proc.terminate()
                    closed_pids.append(int(proc.info["pid"]))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if not closed_pids:
            return {
                "executed": False,
                "verified": False,
                "message": f"No running '{display}' process found.",
            }
        return {
            "executed": True,
            "verified": True,
            "message": f"Closed {display} ({len(closed_pids)} process(es)).",
            "evidence": {"app": raw, "closed_pids": closed_pids},
        }

    if action_name == "desktop.files.read":
        safe_path = _resolve_safe_user_path(str(parameters.get("path", "")))
        if safe_path is None:
            return {
                "executed": False,
                "verified": False,
                "message": "File path is outside user-permitted folders (Documents, Desktop, BABLOO).",
            }
        if not safe_path.is_file():
            return {
                "executed": False,
                "verified": False,
                "message": f"File '{safe_path}' does not exist.",
            }
        content = safe_path.read_text(encoding="utf-8", errors="replace")[:32768]
        return {
            "executed": True,
            "verified": True,
            "message": f"Read {len(content)} characters from '{safe_path.name}'.",
            "evidence": {"path": str(safe_path), "content": content},
        }

    if action_name == "desktop.browser.extract":
        url = str(parameters.get("url", "")).strip()
        if not url.startswith(("https://", "http://")):
            return {"executed": False, "verified": False, "message": "Only http/https public URLs are supported."}
        try:
            resp = httpx.get(url, timeout=8.0, follow_redirects=True, headers={"User-Agent": "BABLOO-AI/1.0"})
            if resp.status_code in (401, 403):
                return {
                    "executed": False,
                    "verified": False,
                    "message": f"Access denied (HTTP {resp.status_code}); BABLOO does not bypass logins or paywalls.",
                }
            resp.raise_for_status()
            html = resp.text
            if any(marker in html.lower() for marker in ("g-recaptcha", "cf-turnstile", "hcaptcha")):
                return {
                    "executed": False,
                    "verified": False,
                    "message": "Target page is gated by a CAPTCHA; BABLOO will not bypass it.",
                }
            title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
            title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else url
            stripped = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
            stripped = re.sub(r"<[^>]+>", " ", stripped)
            text = re.sub(r"\s+", " ", stripped).strip()[:4000]
            return {
                "executed": True,
                "verified": bool(text),
                "message": f"Extracted {len(text)} chars from '{title}'.",
                "evidence": {"url": url, "title": title, "text": text},
            }
        except Exception as exc:
            return {"executed": False, "verified": False, "message": f"Failed to extract page: {exc}"}

    if action_name == "desktop.type_text":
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

    if action_name == "desktop.window.focus":
        target = str(parameters.get("app_name", "")).strip().lower()
        found = _focus_window_by_title(target)
        return {
            "executed": found,
            "verified": found,
            "message": f"Switched focus to '{target}'." if found else f"No open window matching '{target}' was found.",
            "evidence": {"window_query": target},
        }

    if action_name == "system.telemetry.read":
        cpu = psutil.cpu_percent(interval=0.2)
        mem = psutil.virtual_memory()
        battery = psutil.sensors_battery()
        return {
            "executed": True,
            "verified": True,
            "message": f"Windows CPU: {cpu:.1f}%, RAM: {mem.percent:.1f}% used.",
            "evidence": {
                "cpu_percent": cpu,
                "ram_percent": mem.percent,
                "ram_available_gb": round(mem.available / (1024**3), 2),
                "battery_percent": battery.percent if battery else None,
            },
        }

    if action_name == "desktop.file.modify":
        safe_path = _resolve_safe_user_path(str(parameters.get("path", "")))
        if safe_path is None:
            return {
                "executed": False,
                "verified": False,
                "message": "File path is outside user-permitted folders (Documents, Desktop, BABLOO).",
            }
        safe_path.parent.mkdir(parents=True, exist_ok=True)
        content = str(parameters.get("content", ""))
        safe_path.write_text(content, encoding="utf-8")
        return {
            "executed": True,
            "verified": safe_path.exists(),
            "message": f"File '{safe_path.name}' saved in {safe_path.parent}.",
            "evidence": {"path": str(safe_path)},
        }

    if action_name == "desktop.file.delete":
        safe_path = _resolve_safe_user_path(str(parameters.get("path", "")))
        if safe_path is None:
            return {
                "executed": False,
                "verified": False,
                "message": "Refused: file path is outside user-permitted folders.",
            }
        if not safe_path.exists():
            return {"executed": False, "verified": False, "message": f"File '{safe_path}' not found."}
        safe_path.unlink()
        return {
            "executed": True,
            "verified": not safe_path.exists(),
            "message": f"File '{safe_path.name}' deleted.",
            "evidence": {"deleted_path": str(safe_path)},
        }

    if action_name == "desktop.folder.create":
        safe_path = _resolve_safe_user_path(str(parameters.get("path", "")))
        if safe_path is None:
            return {
                "executed": False,
                "verified": False,
                "message": "Folder path is outside user-permitted folders.",
            }
        safe_path.mkdir(parents=True, exist_ok=True)
        return {
            "executed": True,
            "verified": safe_path.is_dir(),
            "message": f"Folder '{safe_path.name}' ready at {safe_path}.",
            "evidence": {"path": str(safe_path)},
        }

    if action_name == "desktop.browser.search":
        query = str(parameters.get("query", "")).strip()
        if not query:
            return {"executed": False, "verified": False, "message": "Empty search query."}
        encoded = urllib.parse.quote_plus(query)
        search_url = f"https://www.google.com/search?q={encoded}"
        opened = webbrowser.open(search_url, new=2)
        summary = _fetch_wikipedia_or_duckduckgo_summary(query)
        return {
            "executed": opened,
            "verified": opened,
            "message": f"Searched for '{query}' in browser." if opened else "Failed to open browser search.",
            "evidence": {"url": search_url, "query": query, "summary": summary},
        }

    if action_name == "desktop.clipboard.read":
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ok = proc.returncode == 0
        return {
            "executed": ok,
            "verified": ok,
            "message": "Read Windows clipboard." if ok else "Failed to read clipboard.",
            "evidence": {"text": proc.stdout if ok else ""},
        }

    if action_name == "desktop.clipboard.write":
        text = str(parameters.get("text", ""))
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
            input=text,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ok = proc.returncode == 0
        return {
            "executed": ok,
            "verified": ok,
            "message": "Copied text to Windows clipboard." if ok else "Failed to write clipboard.",
        }

    if action_name == "desktop.media.control":
        command = str(parameters.get("command") or parameters.get("operation") or "play_pause").lower()
        vk_map = {
            "volume_up": 0xAF,
            "volume_down": 0xAE,
            "mute": 0xAD,
            "play_pause": 0xB3,
            "next": 0xB0,
            "previous": 0xB1,
            "prev": 0xB1,
            "stop": 0xB2,
        }
        vk = vk_map.get(command)
        if vk is None or not hasattr(ctypes, "windll"):
            return {"executed": False, "verified": False, "message": f"Unsupported media command '{command}'."}
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        return {
            "executed": True,
            "verified": True,
            "message": f"Executed media control '{command}'.",
            "evidence": {"command": command},
        }

    if action_name == "desktop.files.roots":
        roots = get_approved_roots()
        return {
            "executed": True,
            "verified": True,
            "message": f"Found {len(roots)} accessible Windows root(s).",
            "evidence": {"roots": roots},
        }

    if action_name == "desktop.files.list":
        return list_directory(parameters.get("path"))

    if action_name == "desktop.files.search":
        return search_filesystem(
            str(parameters.get("query", "")),
            parameters.get("path"),
            max_results=int(parameters.get("max_results", 50)),
        )

    if action_name == "desktop.files.mkdir":
        return make_directory(str(parameters.get("path", "")))

    if action_name == "desktop.files.open":
        return open_path_with_shell(str(parameters.get("path", "")))

    if action_name == "desktop.files.delete":
        return delete_path(
            str(parameters.get("path", "")),
            recursive=bool(parameters.get("recursive", False)),
        )

    if action_name == "desktop.youtube.search":
        query = str(parameters.get("query", "")).strip()
        if not query:
            return {"executed": False, "verified": False, "message": "Empty YouTube search query."}
        encoded = urllib.parse.quote_plus(query)
        search_url = f"https://www.youtube.com/results?search_query={encoded}"
        opened = webbrowser.open(search_url, new=2)
        videos = _fetch_youtube_top_videos(query)
        return {
            "executed": opened,
            "verified": opened,
            "message": f"Searched YouTube for '{query}'." if opened else "Failed to open YouTube search.",
            "evidence": {
                "url": search_url,
                "query": query,
                "videos": videos,
                "top_video_id": videos[0]["video_id"] if videos else None,
                "top_video_title": videos[0]["title"] if videos else None,
            },
        }

    if action_name == "desktop.youtube.play":
        video_id = str(parameters.get("video_id") or "").strip()
        video_title = str(parameters.get("video_title") or "").strip()
        query = str(parameters.get("query") or "").strip()
        if not video_id and query and ("video_id" not in parameters or parameters.get("auto_resolve")):
            matches = _fetch_youtube_top_videos(query, limit=1)
            if matches:
                video_id = matches[0]["video_id"]
                video_title = video_title or matches[0]["title"]
        if not video_id:
            return {
                "executed": False,
                "verified": False,
                "message": f"No unambiguous YouTube video match was found for '{query}'. Search results remain open in browser.",
            }
        watch_url = f"https://www.youtube.com/watch?v={urllib.parse.quote(video_id)}&autoplay=1"
        opened = webbrowser.open(watch_url, new=2)
        verified_title = video_title
        if opened and not verified_title:
            try:
                oembed = httpx.get(
                    "https://www.youtube.com/oembed",
                    params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
                    timeout=3.0,
                )
                if oembed.status_code == 200:
                    verified_title = str(oembed.json().get("title") or "").strip()
            except Exception:
                pass
        return {
            "executed": opened,
            "verified": opened and bool(video_id),
            "message": (
                f"Playing '{verified_title or video_id}' on YouTube."
                if opened
                else "Failed to open YouTube video."
            ),
            "evidence": {"url": watch_url, "video_id": video_id, "title": verified_title},
        }

    if action_name == "desktop.screenshot":
        from datetime import datetime, timezone

        shots_dir = Path.home() / "Documents" / "BablooScreenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = shots_dir / f"screenshot_{ts}.png"
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
            "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
            "$g = [System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size); "
            f"$bmp.Save('{str(out_path).replace(chr(39), chr(39)*2)}', [System.Drawing.Imaging.ImageFormat]::Png); "
            "$g.Dispose(); $bmp.Dispose()"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        ok = proc.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0
        return {
            "executed": ok,
            "verified": ok,
            "message": f"Screenshot saved to {out_path}." if ok else f"Screenshot failed: {proc.stderr.strip()[:160]}",
            "evidence": {
                "path": str(out_path),
                "size_bytes": out_path.stat().st_size if out_path.exists() else 0,
            },
        }

    if action_name == "desktop.volume.set":
        if not hasattr(ctypes, "windll"):
            return {"executed": False, "verified": False, "message": "Windows audio API unavailable."}
        raw_pct = parameters.get("percent", 50)
        try:
            percent = max(0, min(100, int(raw_pct)))
        except (TypeError, ValueError):
            return {"executed": False, "verified": False, "message": f"Invalid volume percentage '{raw_pct}'."}
        user32 = ctypes.windll.user32
        vk_down, vk_up = 0xAE, 0xAF
        for _ in range(50):
            user32.keybd_event(vk_down, 0, 0, 0)
            user32.keybd_event(vk_down, 0, 2, 0)
        steps = round(percent / 2)
        for _ in range(steps):
            user32.keybd_event(vk_up, 0, 0, 0)
            user32.keybd_event(vk_up, 0, 2, 0)
        return {
            "executed": True,
            "verified": True,
            "message": f"Windows volume set to approximately {percent}%.",
            "evidence": {"percent": percent, "steps_applied": steps, "verification_method": "keystroke_sequence"},
        }

    return {
        "executed": False,
        "verified": False,
        "message": f"Unsupported Windows action '{action_name}'.",
    }


def _fetch_wikipedia_or_duckduckgo_summary(query: str) -> str:
    """Best-effort clean text summary for multi-step research+save workflows."""
    try:
        resp = httpx.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=4.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            abstract = data.get("AbstractText") or ""
            topics = [
                t.get("Text", "")
                for t in data.get("RelatedTopics", [])[:5]
                if isinstance(t, dict) and t.get("Text")
            ]
            combined = "\n".join([p for p in [abstract, *topics] if p]).strip()
            if combined:
                return combined
    except Exception:
        pass
    return f"Search opened in browser for: {query}"


def _fetch_youtube_top_videos(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Best-effort extraction of top matching YouTube video IDs and titles without fabricating."""
    try:
        resp = httpx.get(
            "https://www.youtube.com/results",
            params={"search_query": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=4.0,
        )
        if resp.status_code != 200:
            return []
        match = re.search(r"var ytInitialData = (\{.*?\});</script>", resp.text)
        if not match:
            return []
        data = json.loads(match.group(1))
        contents = (
            data.get("contents", {})
            .get("twoColumnSearchResultsRenderer", {})
            .get("primaryContents", {})
            .get("sectionListRenderer", {})
            .get("contents", [])
        )
        videos: list[dict[str, str]] = []
        for section in contents:
            items = section.get("itemSectionRenderer", {}).get("contents", [])
            for item in items:
                vr = item.get("videoRenderer")
                if not isinstance(vr, dict):
                    continue
                vid = vr.get("videoId")
                runs = vr.get("title", {}).get("runs", [])
                title = runs[0].get("text", "") if runs else ""
                if vid and title:
                    videos.append({"video_id": str(vid), "title": str(title)})
                    if len(videos) >= limit:
                        return videos
        return videos
    except Exception:
        return []


def _send_unicode_text(value: str) -> bool:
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

def _focus_window_by_title(query: str) -> bool:
    if not query or not hasattr(ctypes, "windll"):
        return False
    user32 = ctypes.windll.user32
    matched_hwnd: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if query in buf.value.lower():
                    matched_hwnd.append(hwnd)
                    return False
        return True

    user32.EnumWindows(enum_cb, 0)
    if not matched_hwnd:
        return False
    hwnd = matched_hwnd[0]
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True
