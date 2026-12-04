"""Configurable Autonomy Policy Engine (Supervised, Trusted Autonomy, Full Autonomy)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.config import get_settings
from app.security.permissions import ActionPolicy, RiskLevel

AutonomyMode = Literal["supervised", "trusted_autonomy", "full_autonomy"]
_AUTONOMY_STATE_FILE = Path(__file__).resolve().parents[2] / "data" / "autonomy_policy.json"


@dataclass
class AutonomyState:
    """User-configured autonomy and safety guardrails."""

    mode: AutonomyMode = "trusted_autonomy"
    no_prompt_mode: bool = False
    allow_low_risk_auto: bool = True
    allow_medium_risk_auto: bool = False
    allow_high_risk_auto: bool = False
    trusted_actions: list[str] = field(default_factory=list)
    trusted_apps: list[str] = field(
        default_factory=lambda: [
            "youtube",
            "google",
            "github",
            "gmail",
            "calculator",
            "notepad",
            "file explorer",
            "chrome",
            "vscode",
            "vs code",
            "terminal",
            "windows settings",
        ]
    )
    emergency_halted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "no_prompt_mode": self.no_prompt_mode,
            "allow_low_risk_auto": self.allow_low_risk_auto,
            "allow_medium_risk_auto": self.allow_medium_risk_auto,
            "allow_high_risk_auto": self.allow_high_risk_auto,
            "trusted_actions": list(self.trusted_actions),
            "trusted_apps": list(self.trusted_apps),
            "emergency_halted": self.emergency_halted,
        }


_autonomy_state = AutonomyState()


def save_autonomy_state(path: Path | None = None) -> None:
    """Persist autonomy configuration to disk (skipped in test environment unless path specified)."""
    target = path or _AUTONOMY_STATE_FILE
    if path is None and get_settings().env == "test":
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(_autonomy_state.to_dict(), indent=2), encoding="utf-8")


def load_autonomy_state(path: Path | None = None) -> AutonomyState:
    """Load persisted autonomy configuration from disk if present."""
    target = path or _AUTONOMY_STATE_FILE
    if not target.exists():
        return _autonomy_state
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _autonomy_state
    if not isinstance(raw, dict):
        return _autonomy_state
    mode = raw.get("mode")
    if mode in ("supervised", "trusted_autonomy", "full_autonomy"):
        _autonomy_state.mode = mode
    if isinstance(raw.get("no_prompt_mode"), bool):
        _autonomy_state.no_prompt_mode = raw["no_prompt_mode"]
    if isinstance(raw.get("allow_low_risk_auto"), bool):
        _autonomy_state.allow_low_risk_auto = raw["allow_low_risk_auto"]
    if isinstance(raw.get("allow_medium_risk_auto"), bool):
        _autonomy_state.allow_medium_risk_auto = raw["allow_medium_risk_auto"]
    if isinstance(raw.get("allow_high_risk_auto"), bool):
        _autonomy_state.allow_high_risk_auto = raw["allow_high_risk_auto"]
    if isinstance(raw.get("trusted_actions"), list):
        _autonomy_state.trusted_actions = [str(a) for a in raw["trusted_actions"]]
    if isinstance(raw.get("trusted_apps"), list):
        _autonomy_state.trusted_apps = [str(a).strip().lower() for a in raw["trusted_apps"] if str(a).strip()]
    if isinstance(raw.get("emergency_halted"), bool):
        _autonomy_state.emergency_halted = raw["emergency_halted"]
    return _autonomy_state


def get_autonomy_state() -> AutonomyState:
    """Return the active autonomy policy state."""
    return _autonomy_state


def update_autonomy_state(
    *,
    mode: AutonomyMode | None = None,
    no_prompt_mode: bool | None = None,
    allow_low_risk_auto: bool | None = None,
    allow_medium_risk_auto: bool | None = None,
    allow_high_risk_auto: bool | None = None,
    trusted_actions: list[str] | None = None,
    trusted_apps: list[str] | None = None,
    emergency_halted: bool | None = None,
    persist: bool = True,
) -> AutonomyState:
    """Update autonomy policy settings with mode-appropriate defaults and optional disk persistence."""
    if mode is not None:
        _autonomy_state.mode = mode
        if mode == "supervised":
            _autonomy_state.no_prompt_mode = False
            _autonomy_state.allow_low_risk_auto = True
            _autonomy_state.allow_medium_risk_auto = False
            _autonomy_state.allow_high_risk_auto = False
        elif mode == "trusted_autonomy":
            _autonomy_state.allow_low_risk_auto = True
            if allow_medium_risk_auto is None:
                _autonomy_state.allow_medium_risk_auto = True
            if allow_high_risk_auto is None:
                _autonomy_state.allow_high_risk_auto = False
        elif mode == "full_autonomy":
            _autonomy_state.allow_low_risk_auto = True
            if allow_medium_risk_auto is None:
                _autonomy_state.allow_medium_risk_auto = True
            if allow_high_risk_auto is None:
                _autonomy_state.allow_high_risk_auto = True

    if no_prompt_mode is not None:
        _autonomy_state.no_prompt_mode = no_prompt_mode
        if no_prompt_mode:
            if mode is None:
                _autonomy_state.mode = "full_autonomy"
            if allow_low_risk_auto is None:
                _autonomy_state.allow_low_risk_auto = True
            if allow_medium_risk_auto is None:
                _autonomy_state.allow_medium_risk_auto = True
            if allow_high_risk_auto is None:
                _autonomy_state.allow_high_risk_auto = True

    if allow_low_risk_auto is not None:
        _autonomy_state.allow_low_risk_auto = allow_low_risk_auto
    if allow_medium_risk_auto is not None:
        _autonomy_state.allow_medium_risk_auto = allow_medium_risk_auto
    if allow_high_risk_auto is not None:
        _autonomy_state.allow_high_risk_auto = allow_high_risk_auto
    if trusted_actions is not None:
        _autonomy_state.trusted_actions = trusted_actions
    if trusted_apps is not None:
        _autonomy_state.trusted_apps = [a.strip().lower() for a in trusted_apps if a.strip()]
    if emergency_halted is not None:
        _autonomy_state.emergency_halted = emergency_halted

    if persist:
        save_autonomy_state()

    return _autonomy_state


def evaluate_autonomy_gate(
    policy: ActionPolicy,
    parameters: dict[str, Any],
    state: AutonomyState | None = None,
) -> tuple[bool, bool, str]:
    """
    Evaluate whether an action is blocked, requires confirmation, or executes immediately.
    Returns (allowed_to_proceed, requires_confirmation, reason).
    """
    cfg = state or _autonomy_state

    if cfg.emergency_halted:
        return False, False, "Emergency Stop is active. Resume autonomy in Security Center before executing actions."

    # Explicit action-level confirmation is a hard safety requirement.
    # No-Prompt Mode must never override this policy.
    if policy.requires_confirmation:
        return True, True, "This action explicitly requires user confirmation."

    # Safety invariant: irreversible actions and financial transactions ALWAYS require explicit confirmation.
    if policy.irreversible or policy.financial:
        return True, True, "Irreversible or financial action always requires explicit confirmation."

    app_name = str(parameters.get("app_name", "")).strip().lower()

    # 1. LOW RISK
    if policy.risk_level == RiskLevel.LOW:
        if cfg.no_prompt_mode:
            return True, False, "No-Prompt Mode active: low-risk action permitted immediately."
        if cfg.mode == "supervised" and policy.action_name == "desktop.app.launch":
            # In Supervised Mode, launching apps requires approval unless explicitly opted into low-risk auto
            return True, True, "Supervised mode requires approval for launching applications."
        if cfg.allow_low_risk_auto:
            return True, False, "Low-risk action permitted for immediate execution."
        return True, True, "Low-risk auto-execution disabled by user."

    # 2. MEDIUM RISK
    if policy.risk_level == RiskLevel.MEDIUM:
        if cfg.no_prompt_mode:
            return True, False, "No-Prompt Mode active: medium-risk action permitted immediately."
        if cfg.mode == "supervised":
            return True, True, "Supervised mode requires confirmation for medium-risk actions."
        if policy.action_name in cfg.trusted_actions or (app_name and app_name in cfg.trusted_apps):
            return True, False, "Explicitly trusted action/app permitted under autonomy policy."
        if cfg.allow_medium_risk_auto:
            return True, False, "Medium-risk action permitted by autonomy configuration."
        return True, True, "Medium-risk action requires user confirmation."

    # 3. HIGH / CRITICAL RISK (non-irreversible, non-financial)
    if cfg.no_prompt_mode and cfg.allow_high_risk_auto:
        return True, False, "No-Prompt Mode active: authorized non-irreversible high-risk action permitted."
    if cfg.mode == "full_autonomy" and cfg.allow_high_risk_auto and policy.action_name in cfg.trusted_actions:
        return True, False, "Explicitly trusted high-risk action permitted in Full Autonomy Mode."

    return True, True, f"{policy.risk_level.value.capitalize()}-risk action requires explicit confirmation."
