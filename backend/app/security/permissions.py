"""Permission registry, action allowlist, and risk classification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class RiskLevel(str, Enum):
    """Risk classification for every BABLOO action."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class ActionPolicy:
    """Allowlist entry defining required scope, risk level, and safety flags."""

    action_name: str
    required_scope: str
    risk_level: RiskLevel
    requires_confirmation: bool
    allowed_platforms: tuple[str, ...]
    description: str
    irreversible: bool = False
    financial: bool = False


# Explicit Action Allowlist — any action not listed here is denied by default.
ACTION_ALLOWLIST: dict[str, ActionPolicy] = {
    # --- LOW RISK ---
    "system.telemetry.read": ActionPolicy(
        action_name="system.telemetry.read",
        required_scope="device:read",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows", "android", "ios", "backend"),
        description="Read CPU, RAM, battery, and active device telemetry.",
    ),
    "memory.read": ActionPolicy(
        action_name="memory.read",
        required_scope="memory:read",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("backend",),
        description="Search or read user-controlled memory entries.",
    ),
    "memory.write": ActionPolicy(
        action_name="memory.write",
        required_scope="memory:write",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("backend",),
        description="Store a user-requested memory entry.",
    ),
    "desktop.type_text": ActionPolicy(
        action_name="desktop.type_text",
        required_scope="desktop:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Type user-provided text into a specifically requested Windows application.",
    ),
    "desktop.window.focus": ActionPolicy(
        action_name="desktop.window.focus",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Focus an existing non-elevated Windows application window.",
    ),
    "desktop.app.launch": ActionPolicy(
        action_name="desktop.app.launch",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Open approved applications, validated HTTPS websites, or folders on Windows.",
    ),
    "desktop.media.control": ActionPolicy(
        action_name="desktop.media.control",
        required_scope="desktop:media",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Adjust Windows volume or media playback state.",
    ),
    "desktop.browser.search": ActionPolicy(
        action_name="desktop.browser.search",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Search a query in the browser using a validated HTTPS search URL.",
    ),
    "desktop.clipboard.read": ActionPolicy(
        action_name="desktop.clipboard.read",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Read text from the Windows clipboard.",
    ),
    "desktop.clipboard.write": ActionPolicy(
        action_name="desktop.clipboard.write",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Copy text to the Windows clipboard.",
    ),
    "desktop.folder.create": ActionPolicy(
        action_name="desktop.folder.create",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Create a folder inside user-permitted workspace directories.",
    ),
    "android.settings.open": ActionPolicy(
        action_name="android.settings.open",
        required_scope="android:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android", "ios"),
        description="Open an official OS Settings panel (never bypasses OS restrictions).",
    ),
    "mobile.app.list": ActionPolicy(
        action_name="mobile.app.list",
        required_scope="device:read",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android", "ios"),
        description="List installed/launchable applications available to BABLOO.",
    ),
    "mobile.battery.read": ActionPolicy(
        action_name="mobile.battery.read",
        required_scope="device:read",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android", "ios"),
        description="Read actual device battery percentage and charging state.",
    ),
    "mobile.storage.read": ActionPolicy(
        action_name="mobile.storage.read",
        required_scope="device:read",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android", "ios"),
        description="Read actual device internal storage usage and free space.",
    ),
    "mobile.volume.set": ActionPolicy(
        action_name="mobile.volume.set",
        required_scope="android:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android", "ios"),
        description="Set media/system volume percentage via OS audio manager.",
    ),
    "mobile.notification.list": ActionPolicy(
        action_name="mobile.notification.list",
        required_scope="android:notifications",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("android",),
        description="List active notifications captured with explicit NotificationListener permission.",
    ),
    # --- MEDIUM RISK ---
    "desktop.files.roots": ActionPolicy(
        action_name="desktop.files.roots",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="List accessible Windows drives and approved filesystem roots.",
    ),
    "desktop.files.list": ActionPolicy(
        action_name="desktop.files.list",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="List real files and folders inside an approved directory.",
    ),
    "desktop.files.search": ActionPolicy(
        action_name="desktop.files.search",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Search real filesystem entries inside an approved directory.",
    ),
    "desktop.files.mkdir": ActionPolicy(
        action_name="desktop.files.mkdir",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Create a directory inside an approved filesystem root.",
    ),
    "desktop.files.open": ActionPolicy(
        action_name="desktop.files.open",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Open an approved file or folder using Windows shell integration.",
    ),
    "desktop.youtube.search": ActionPolicy(
        action_name="desktop.youtube.search",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Search YouTube for videos or songs and open results in the browser.",
    ),
    "desktop.youtube.play": ActionPolicy(
        action_name="desktop.youtube.play",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Open and play an unambiguous matched YouTube video in the browser.",
    ),
    "desktop.screenshot": ActionPolicy(
        action_name="desktop.screenshot",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Capture a Windows desktop screenshot into Documents/BablooScreenshots.",
    ),
    "desktop.volume.set": ActionPolicy(
        action_name="desktop.volume.set",
        required_scope="desktop:media",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Set Windows master audio volume percentage.",
    ),
    "desktop.app.close": ActionPolicy(
        action_name="desktop.app.close",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Close an allowlisted Windows application.",
    ),
    "desktop.files.read": ActionPolicy(
        action_name="desktop.files.read",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Read a text file inside user-permitted workspace folders.",
    ),
    "desktop.browser.extract": ActionPolicy(
        action_name="desktop.browser.extract",
        required_scope="desktop:control",
        risk_level=RiskLevel.LOW,
        requires_confirmation=False,
        allowed_platforms=("windows",),
        description="Extract public text from a non-gated web page.",
    ),
    "desktop.files.delete": ActionPolicy(
        action_name="desktop.files.delete",
        required_scope="desktop:admin",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Permanently delete an approved file or folder (requires confirmation).",
        irreversible=True,
    ),
    "memory.delete": ActionPolicy(
        action_name="memory.delete",
        required_scope="memory:write",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("backend",),
        description="Delete a stored memory entry.",
        irreversible=True,
    ),
    "desktop.app.install": ActionPolicy(
        action_name="desktop.app.install",
        required_scope="desktop:admin",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Install an approved application package via winget.",
    ),
    "desktop.file.modify": ActionPolicy(
        action_name="desktop.file.modify",
        required_scope="desktop:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Create or modify a file inside user-permitted workspace folders.",
    ),
    "desktop.preferences.set": ActionPolicy(
        action_name="desktop.preferences.set",
        required_scope="desktop:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Change permitted desktop user preferences.",
    ),
    "android.app.launch": ActionPolicy(
        action_name="android.app.launch",
        required_scope="android:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("android",),
        description="Launch an installed Android app via AppLauncher.",
    ),
    "mobile.brightness.set": ActionPolicy(
        action_name="mobile.brightness.set",
        required_scope="android:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("android", "ios"),
        description="Adjust screen brightness within OS-permitted bounds.",
    ),
    "ios.url.open": ActionPolicy(
        action_name="ios.url.open",
        required_scope="ios:control",
        risk_level=RiskLevel.MEDIUM,
        requires_confirmation=True,
        allowed_platforms=("ios",),
        description="Open a supported iOS application via Apple URL scheme.",
    ),
    # --- HIGH / CRITICAL RISK ---
    "desktop.file.delete": ActionPolicy(
        action_name="desktop.file.delete",
        required_scope="desktop:admin",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Permanently delete a file inside user-permitted folders (irreversible).",
        irreversible=True,
    ),
    "desktop.powershell.run": ActionPolicy(
        action_name="desktop.powershell.run",
        required_scope="desktop:admin",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Run a permitted administrative PowerShell command.",
    ),
    "desktop.security.change": ActionPolicy(
        action_name="desktop.security.change",
        required_scope="desktop:admin",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Modify Windows firewall or security settings (irreversible).",
        irreversible=True,
    ),
    "desktop.file.share": ActionPolicy(
        action_name="desktop.file.share",
        required_scope="desktop:admin",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Upload or share a private file externally.",
        irreversible=True,
    ),
    "finance.transaction": ActionPolicy(
        action_name="finance.transaction",
        required_scope="desktop:admin",
        risk_level=RiskLevel.CRITICAL,
        requires_confirmation=True,
        allowed_platforms=("windows", "android", "ios", "backend"),
        description="Execute a purchase or external financial transaction (always requires confirmation).",
        irreversible=True,
        financial=True,
    ),
    "mobile.notification.reply": ActionPolicy(
        action_name="mobile.notification.reply",
        required_scope="android:notifications",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("android",),
        description="Send a user-approved reply via an official Android Notification RemoteInput action.",
        irreversible=True,
    ),
    "vision.camera.enable": ActionPolicy(
        action_name="vision.camera.enable",
        required_scope="vision:control",
        risk_level=RiskLevel.HIGH,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Enable webcam face/eye tracking with explicit user consent.",
    ),
    "system.process.terminate": ActionPolicy(
        action_name="system.process.terminate",
        required_scope="desktop:admin",
        risk_level=RiskLevel.CRITICAL,
        requires_confirmation=True,
        allowed_platforms=("windows",),
        description="Terminate a running non-system process.",
        irreversible=True,
    ),
}

# Known permission scopes for device registration & validation
PERMISSION_REGISTRY: dict[str, str] = {
    "command:execute": "Submit natural language commands to BABLOO Core.",
    "device:read": "Read device status and telemetry.",
    "device:manage": "Pair devices, inspect audit logs, and manage scopes.",
    "memory:read": "Search and read user-controlled memories.",
    "memory:write": "Create, update, and delete user-controlled memories.",
    "desktop:control": "Control non-elevated Windows windows, folders, and whitelisted apps.",
    "desktop:media": "Control Windows volume and media playback.",
    "desktop:admin": "High-risk desktop actions (installation, PowerShell, deletion, security).",
    "android:control": "Control permitted Android actions via native Kotlin modules.",
    "android:notifications": "Read and reply to notifications via explicit NotificationListenerService grant.",
    "ios:control": "Invoke Apple-supported URL schemes, Shortcuts, and iOS device info.",
    "vision:control": "Toggle opt-in webcam tracking.",
}


def get_action_policy(action_name: str) -> ActionPolicy | None:
    """Look up an action in the allowlist. Returns None if not allowlisted."""
    return ACTION_ALLOWLIST.get(action_name)


def check_permission(
    granted_scopes: list[str],
    action_name: str,
    target_platform: str,
) -> tuple[bool, str, ActionPolicy | None]:
    """Verify action is allowlisted, supported on target platform, and permitted by scopes."""
    policy = get_action_policy(action_name)
    if policy is None:
        return False, f"Action '{action_name}' is not in the BABLOO action allowlist.", None

    if target_platform not in policy.allowed_platforms:
        return (
            False,
            f"Action '{action_name}' is not permitted on platform '{target_platform}'.",
            policy,
        )

    if policy.required_scope not in granted_scopes and "*" not in granted_scopes:
        return (
            False,
            f"Missing required scope '{policy.required_scope}' for action '{action_name}'.",
            policy,
        )

    return True, "Allowed", policy
