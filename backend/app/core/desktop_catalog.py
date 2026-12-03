"""Explicit allowlist and validated URL mapping for Windows Desktop execution."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DesktopTargetSpec:
    """Validated target specification for Windows Desktop."""

    canonical_name: str
    display_name: str
    kind: str  # url | app | uri
    target: str


APPROVED_DESKTOP_TARGETS: dict[str, DesktopTargetSpec] = {
    "youtube": DesktopTargetSpec(
        canonical_name="youtube",
        display_name="YouTube",
        kind="url",
        target="https://www.youtube.com",
    ),
    "google": DesktopTargetSpec(
        canonical_name="google",
        display_name="Google",
        kind="url",
        target="https://www.google.com",
    ),
    "github": DesktopTargetSpec(
        canonical_name="github",
        display_name="GitHub",
        kind="url",
        target="https://github.com",
    ),
    "gmail": DesktopTargetSpec(
        canonical_name="gmail",
        display_name="Gmail",
        kind="url",
        target="https://mail.google.com",
    ),
    "calculator": DesktopTargetSpec(
        canonical_name="calculator",
        display_name="Calculator",
        kind="app",
        target="calc.exe",
    ),
    "calc": DesktopTargetSpec(
        canonical_name="calculator",
        display_name="Calculator",
        kind="app",
        target="calc.exe",
    ),
    "notepad": DesktopTargetSpec(
        canonical_name="notepad",
        display_name="Notepad",
        kind="app",
        target="notepad.exe",
    ),
    "file explorer": DesktopTargetSpec(
        canonical_name="file explorer",
        display_name="File Explorer",
        kind="app",
        target="explorer.exe",
    ),
    "explorer": DesktopTargetSpec(
        canonical_name="file explorer",
        display_name="File Explorer",
        kind="app",
        target="explorer.exe",
    ),
    "windows settings": DesktopTargetSpec(
        canonical_name="windows settings",
        display_name="Windows Settings",
        kind="uri",
        target="ms-settings:",
    ),
    "settings": DesktopTargetSpec(
        canonical_name="windows settings",
        display_name="Windows Settings",
        kind="uri",
        target="ms-settings:",
    ),
    "chrome": DesktopTargetSpec(
        canonical_name="chrome",
        display_name="Google Chrome",
        kind="app",
        target="chrome",
    ),
    "google chrome": DesktopTargetSpec(
        canonical_name="chrome",
        display_name="Google Chrome",
        kind="app",
        target="chrome",
    ),
    "vscode": DesktopTargetSpec(
        canonical_name="vscode",
        display_name="Visual Studio Code",
        kind="app",
        target="code",
    ),
    "vs code": DesktopTargetSpec(
        canonical_name="vscode",
        display_name="Visual Studio Code",
        kind="app",
        target="code",
    ),
    "visual studio code": DesktopTargetSpec(
        canonical_name="vscode",
        display_name="Visual Studio Code",
        kind="app",
        target="code",
    ),
    "vs-code": DesktopTargetSpec(
        canonical_name="vscode",
        display_name="Visual Studio Code",
        kind="app",
        target="code",
    ),
    "edge": DesktopTargetSpec(
        canonical_name="edge",
        display_name="Microsoft Edge",
        kind="app",
        target="msedge.exe",
    ),
    "microsoft edge": DesktopTargetSpec(
        canonical_name="edge",
        display_name="Microsoft Edge",
        kind="app",
        target="msedge.exe",
    ),
    "paint": DesktopTargetSpec(
        canonical_name="paint",
        display_name="Paint",
        kind="app",
        target="mspaint.exe",
    ),
    "terminal": DesktopTargetSpec(
        canonical_name="terminal",
        display_name="Windows Terminal",
        kind="app",
        target="wt.exe",
    ),
    "cmd": DesktopTargetSpec(
        canonical_name="cmd",
        display_name="Command Prompt",
        kind="app",
        target="cmd.exe",
    ),
    "powershell": DesktopTargetSpec(
        canonical_name="powershell",
        display_name="Windows PowerShell",
        kind="app",
        target="powershell.exe",
    ),
}


def validate_desktop_target(raw_name: str) -> DesktopTargetSpec | None:
    """Return a validated DesktopTargetSpec if allowlisted, otherwise None."""
    key = raw_name.strip().lower()
    return APPROVED_DESKTOP_TARGETS.get(key)
