"""Execution verification and safe transient-retry assessment for BABLOO Agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agent.state import AgentStep


@dataclass
class VerificationResult:
    """Outcome of verifying an agent step's execution evidence."""

    ok: bool
    retryable: bool = False
    reason: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)


class ExecutionVerifier:
    """Verifies real device execution and determines if a transient retry is safe."""

    _TRANSIENT_KEYWORDS = (
        "timed out",
        "timeout",
        "temporarily unavailable",
        "connection reset",
        "try again",
    )

    def verify(self, step: AgentStep, dispatch_result: dict[str, Any]) -> VerificationResult:
        executed = bool(dispatch_result.get("executed", False))
        verified = bool(dispatch_result.get("verified", False))
        evidence = dict(dispatch_result.get("evidence") or {})

        if executed and verified:
            return VerificationResult(
                ok=True,
                retryable=False,
                reason="Execution verified.",
                evidence=evidence,
            )

        error_text = str(
            dispatch_result.get("error")
            or dispatch_result.get("message")
            or "Execution could not be verified."
        )
        lower_err = error_text.lower()
        status = str(dispatch_result.get("status") or "").lower()
        is_transient = status in {"timeout", "transient_error"} or any(
            kw in lower_err for kw in self._TRANSIENT_KEYWORDS
        )
        return VerificationResult(
            ok=False,
            retryable=bool(step.idempotent and is_transient),
            reason=error_text,
            evidence=evidence,
        )
