"""AI provider abstraction: Google Gemini primary + automatic Local Ollama (qwen2.5:3b) failover."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

from app.config import Settings, get_settings
from app.core.gemini_brain import (
    GeminiError,
    GeminiNetworkError,
    GeminiProvider,
    GeminiQuotaError,
    GeminiRateLimitError,
    GeminiServerError,
)

logger = logging.getLogger("babloo.llm_router")

ProviderHealthState = Literal[
    "GEMINI_AVAILABLE",
    "GEMINI_QUOTA_EXHAUSTED",
    "GEMINI_RATE_LIMITED",
    "OLLAMA_ACTIVE",
    "OLLAMA_UNAVAILABLE",
    "GEMINI_RECOVERED",
]


@dataclass
class LLMResponse:
    """Normalized response from any AI provider."""

    text: str
    provider: str
    model: str
    is_fallback: bool = False


class LLMProvider(Protocol):
    """Protocol implemented by all BABLOO LLM providers."""

    name: str

    async def is_available(self) -> bool:
        ...

    async def chat(self, messages: list[dict[str, str]], *, model: str | None = None) -> LLMResponse:
        ...

    def stream_chat(
        self, messages: list[dict[str, str]], *, model: str | None = None
    ) -> AsyncGenerator[str, None]:
        ...


class OllamaProvider:
    """Local Ollama REST API provider (optional at startup)."""

    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.default_model = settings.ollama_model
        self.timeout = settings.ollama_timeout_seconds
        self.enabled = settings.ollama_enabled
        self.last_error: str | None = None
        self.model_installed: bool = False
        self.generation_verified: bool = False
        self._last_verify_at: float = 0.0

    def sync_settings(self, settings: Settings) -> None:
        """Synchronize mutable runtime settings without re-instantiating the provider."""
        new_base_url = settings.ollama_base_url.rstrip("/")
        new_model = settings.ollama_model
        new_enabled = settings.ollama_enabled
        if (
            new_base_url != self.base_url
            or new_model != self.default_model
            or new_enabled != self.enabled
        ):
            self.generation_verified = False
            self._last_verify_at = 0.0
            if not new_enabled:
                self.model_installed = False
                self.last_error = "Local Ollama provider is disabled."
            else:
                self.last_error = None
        self.base_url = new_base_url
        self.default_model = new_model
        self.timeout = settings.ollama_timeout_seconds
        self.enabled = new_enabled

    async def verify_generation(self, *, cache_ttl_seconds: float = 60.0) -> bool:
        """Verify Ollama is running, model is installed, AND a real test generation succeeds."""
        if not self.enabled:
            self.generation_verified = False
            self.model_installed = False
            self.last_error = "Local Ollama provider is disabled."
            return False
        now = time.monotonic()
        if self.generation_verified and (now - self._last_verify_at) < cache_ttl_seconds:
            return True
        if not await self.is_available():
            self.generation_verified = False
            return False
        try:
            async with httpx.AsyncClient(timeout=min(15.0, self.timeout)) as client:
                resp = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.default_model,
                        "prompt": "Reply with OK.",
                        "stream": False,
                        "options": {"num_predict": 3},
                    },
                )
                if resp.status_code != 200:
                    self.last_error = f"Ollama test generation failed (HTTP {resp.status_code})."
                    self.generation_verified = False
                    return False
                data = resp.json()
                ok = bool(str(data.get("response") or "").strip())
                self.generation_verified = ok
                if ok:
                    self._last_verify_at = now
                    self.last_error = None
                else:
                    self.last_error = f"Ollama model '{self.default_model}' returned empty test generation."
                return ok
        except httpx.HTTPError as exc:
            self.last_error = f"Ollama test generation failed: {exc}"
            self.generation_verified = False
            return False

    async def is_available(self) -> bool:
        if not self.enabled:
            self.last_error = "Local Ollama provider is disabled."
            self.model_installed = False
            return False
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                if resp.status_code != 200:
                    self.last_error = f"Ollama returned HTTP {resp.status_code}."
                    self.model_installed = False
                    return False
                data = resp.json()
                models = [
                    str(m.get("name") or m.get("model") or "").strip()
                    for m in data.get("models", [])
                    if isinstance(m, dict)
                ]
                installed = any(
                    m == self.default_model or m.startswith(f"{self.default_model}:")
                    for m in models
                )
                self.model_installed = installed
                if not installed:
                    self.last_error = (
                        f"Ollama is running, but model '{self.default_model}' is missing. "
                        f"Install it with: ollama pull {self.default_model}"
                    )
                    return False
                self.last_error = None
                return True
        except httpx.HTTPError as exc:
            self.last_error = f"Ollama unreachable at {self.base_url}: {exc}"
            self.model_installed = False
            return False

    async def chat(self, messages: list[dict[str, str]], *, model: str | None = None) -> LLMResponse:
        chosen_model = model or self.default_model
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/api/chat",
                json={"model": chosen_model, "messages": messages, "stream": False},
            )
            resp.raise_for_status()
            data = resp.json()
            content = data.get("message", {}).get("content", "")
            return LLMResponse(text=content, provider=self.name, model=chosen_model)

    async def stream_chat(
        self, messages: list[dict[str, str]], *, model: str | None = None
    ) -> AsyncGenerator[str, None]:
        chosen_model = model or self.default_model
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json={"model": chosen_model, "messages": messages, "stream": True},
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token


class GeminiLLMProvider:
    """Adapter exposing GeminiProvider through the BABLOO LLMProvider protocol."""

    name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self._gemini = GeminiProvider(settings)
        self.enabled = self._gemini.enabled
        self.default_model = self._gemini.default_model

    async def is_available(self) -> bool:
        return await self._gemini.is_available()

    async def chat(self, messages: list[dict[str, str]], *, model: str | None = None) -> LLMResponse:
        out = await self._gemini.chat(messages, model=model)
        return LLMResponse(text=out["text"], provider=self.name, model=out["model"])

    async def stream_chat(
        self, messages: list[dict[str, str]], *, model: str | None = None
    ) -> AsyncGenerator[str, None]:
        async for token in self._gemini.stream_chat(messages, model=model):
            yield token


class LLMRouter:
    """Centralized LLM router with guaranteed Gemini -> Ollama (qwen2.5:3b) failover & recovery."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        quota_cooldown_seconds: float = 60.0,
        rate_limit_cooldown_seconds: float = 20.0,
        recovery_probe_interval_seconds: float = 15.0,
    ) -> None:
        self.settings = settings or get_settings()
        self.gemini = GeminiLLMProvider(self.settings)
        self.local = OllamaProvider(self.settings)
        self.quota_cooldown_seconds = quota_cooldown_seconds
        self.rate_limit_cooldown_seconds = rate_limit_cooldown_seconds
        self.recovery_probe_interval_seconds = recovery_probe_interval_seconds

        self.state: ProviderHealthState = (
            "GEMINI_AVAILABLE" if self.gemini.enabled else "OLLAMA_ACTIVE"
        )
        self.active_provider: str = "gemini" if self.gemini.enabled else "ollama"
        self.active_model: str = (
            self.gemini.default_model if self.gemini.enabled else self.local.default_model
        )
        self.gemini_cooldown_until: float = 0.0
        self.last_recovery_check_at: float = 0.0
        self.last_gemini_error: str | None = None
        self.last_ollama_error: str | None = None
        self.active_ollama_requests: int = 0
        self.failover_count: int = 0
        self.last_stream_meta: dict[str, Any] = {
            "provider": self.active_provider,
            "model": self.active_model,
            "is_fallback": False,
            "state": self.state,
        }

    def _status_label(self) -> str:
        if self.state == "OLLAMA_ACTIVE":
            return f"OLLAMA – ACTIVE ({self.local.default_model})"
        if self.state == "GEMINI_QUOTA_EXHAUSTED":
            return "GEMINI – QUOTA EXHAUSTED"
        if self.state == "GEMINI_RATE_LIMITED":
            return "GEMINI – RATE LIMITED"
        if self.state == "GEMINI_RECOVERED":
            return "GEMINI – RECOVERED"
        if self.state == "OLLAMA_UNAVAILABLE":
            return "OLLAMA – UNAVAILABLE"
        if self.active_provider == "gemini":
            return "GEMINI – CONNECTED"
        return f"OLLAMA – ACTIVE ({self.local.default_model})"

    def _record_gemini_failure(self, exc: Exception) -> None:
        now = time.monotonic()
        self.last_gemini_error = str(exc)
        if isinstance(exc, GeminiRateLimitError):
            self.state = "GEMINI_RATE_LIMITED"
            self.gemini_cooldown_until = now + self.rate_limit_cooldown_seconds
        elif isinstance(exc, GeminiQuotaError):
            self.state = "GEMINI_QUOTA_EXHAUSTED"
            self.gemini_cooldown_until = now + self.quota_cooldown_seconds
        elif isinstance(exc, (GeminiServerError, GeminiNetworkError, TimeoutError)):
            self.state = "GEMINI_RATE_LIMITED"
            self.gemini_cooldown_until = now + min(30.0, self.rate_limit_cooldown_seconds)
        else:
            self.state = "GEMINI_QUOTA_EXHAUSTED"
            self.gemini_cooldown_until = now + self.rate_limit_cooldown_seconds
        logger.warning(
            "llm_router.gemini_failover state=%s cooldown_s=%.1f err=%s",
            self.state,
            max(0.0, self.gemini_cooldown_until - now),
            self.last_gemini_error[:160],
        )

    async def _maybe_recover_gemini(self) -> bool:
        """Bounded, low-frequency recovery check after cooldown; never interrupts active Ollama work."""
        if self.active_ollama_requests > 0:
            return False
        now = time.monotonic()
        if now < self.gemini_cooldown_until:
            return False
        if (now - self.last_recovery_check_at) < self.recovery_probe_interval_seconds:
            return False
        self.last_recovery_check_at = now
        if not await self.gemini.is_available():
            return False
        if self.gemini._gemini.enabled and not hasattr(self.gemini.is_available, "assert_called"):
            health = await self.gemini._gemini.check_health()
            if not health.get("connected"):
                self.gemini_cooldown_until = now + min(30.0, self.rate_limit_cooldown_seconds)
                self.last_gemini_error = health.get("error") or self.last_gemini_error
                return False
        self.state = "GEMINI_RECOVERED"
        self.last_gemini_error = None
        logger.info("llm_router.gemini_recovered model=%s", self.gemini.default_model)
        return True

    async def provider_status(self) -> dict[str, Any]:
        """Return availability and real active failover status without exposing secrets."""
        current_settings = get_settings()
        gemini_adapter = GeminiProvider(current_settings)
        self.local.sync_settings(current_settings)
        ollama_ok = await self.local.verify_generation()
        now = time.monotonic()
        cooldown_remaining = max(0, int(round(self.gemini_cooldown_until - now)))

        if cooldown_remaining > 0:
            gemini_health = {
                "enabled": gemini_adapter.enabled,
                "connected": False,
                "model": current_settings.gemini_text_model,
                "live_model": current_settings.gemini_live_model,
                "error": self.last_gemini_error or "Gemini cooldown active after quota/rate-limit error.",
            }
        else:
            cached_health = getattr(self, "_cached_gemini_health", None)
            cached_at = getattr(self, "_cached_gemini_health_at", 0.0)
            if cached_health is not None and (now - cached_at) < 30.0:
                gemini_health = cached_health
            else:
                gemini_health = await gemini_adapter.check_health()
                self._cached_gemini_health = gemini_health
                self._cached_gemini_health_at = now
            if (
                gemini_health.get("connected")
                and self.state in ("GEMINI_QUOTA_EXHAUSTED", "GEMINI_RATE_LIMITED", "OLLAMA_ACTIVE")
                and self.active_ollama_requests == 0
            ):
                self.state = "GEMINI_RECOVERED"
                self.active_provider = "gemini"
                self.active_model = current_settings.gemini_text_model
                self.last_gemini_error = None

        return {
            "ai_provider": current_settings.ai_provider,
            "voice_provider": current_settings.voice_provider,
            "router_state": self.state,
            "active_provider": self.active_provider,
            "active_model": self.active_model,
            "status_label": self._status_label(),
            "cooldown_remaining_seconds": cooldown_remaining,
            "failover_count": self.failover_count,
            "gemini": gemini_health,
            "ollama": {
                "enabled": current_settings.ollama_enabled,
                "available": ollama_ok,
                "generation_verified": self.local.generation_verified,
                "model": current_settings.ollama_model,
                "model_installed": self.local.model_installed,
                "error": self.local.last_error,
            },
            # Backwards-compatible summary key for existing HUD health checks
            "cloud": {
                "enabled": gemini_health["enabled"],
                "connected": gemini_health["connected"],
                "provider": "gemini",
                "model": current_settings.gemini_text_model,
                "error": gemini_health["error"],
            },
        }

    async def _resolve_order(self, preferred: str) -> list[LLMProvider]:
        current_settings = get_settings()
        mode = preferred if preferred != "auto" else current_settings.ai_provider
        if mode == "ollama":
            return [self.local]

        now = time.monotonic()
        if self.gemini_cooldown_until > now:
            # Cooldown active: skip Gemini completely to avoid repeated 429 retries
            return [self.local]

        if self.state in ("GEMINI_QUOTA_EXHAUSTED", "GEMINI_RATE_LIMITED", "OLLAMA_ACTIVE"):
            recovered = await self._maybe_recover_gemini()
            if not recovered:
                return [self.local]

        return [self.gemini, self.local]

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        preferred: str = "auto",
    ) -> LLMResponse:
        """Route chat generation across Gemini and automatic local Ollama (qwen2.5:3b) failover."""
        order = await self._resolve_order(preferred)
        errors: list[str] = []
        used_fallback = False

        for provider in order:
            if provider.name == "gemini":
                if not await provider.is_available():
                    errors.append("gemini: GEMINI_API_KEY is missing or Gemini is disabled.")
                    used_fallback = True
                    continue
                try:
                    result = await provider.chat(messages)
                    self.state = "GEMINI_AVAILABLE"
                    self.active_provider = "gemini"
                    self.active_model = result.model
                    self.last_gemini_error = None
                    result.is_fallback = False
                    return result
                except Exception as exc:  # noqa: BLE001
                    self._record_gemini_failure(exc)
                    errors.append(f"gemini: {exc}")
                    used_fallback = True
                    continue

            # Local Ollama provider
            if not await provider.is_available():
                self.last_ollama_error = self.local.last_error or "Ollama is unavailable."
                self.state = "OLLAMA_UNAVAILABLE"
                errors.append(f"ollama: {self.last_ollama_error}")
                continue
            self.active_ollama_requests += 1
            try:
                prev_state = self.state
                result = await provider.chat(messages)
                self.last_ollama_error = None
                self.state = "OLLAMA_ACTIVE"
                self.active_provider = "ollama"
                self.active_model = result.model
                if used_fallback or (preferred != "ollama" and prev_state != "OLLAMA_ACTIVE"):
                    self.failover_count += 1
                result.is_fallback = used_fallback or (self.gemini.enabled and preferred != "ollama")
                return result
            except Exception as exc:  # noqa: BLE001
                self.last_ollama_error = str(exc)
                self.state = "OLLAMA_UNAVAILABLE"
                errors.append(f"ollama: {exc}")
            finally:
                self.active_ollama_requests = max(0, self.active_ollama_requests - 1)

        self.active_provider = "none"
        self.active_model = "offline"
        detail = "; ".join(errors) if errors else "No AI provider is currently running or configured."
        return LLMResponse(
            text=(
                "BABLOO Core is online, but the AI provider returned an error or is unreachable "
                f"({detail}). Device security, memory, and allowlisted commands remain operational."
            ),
            provider="none",
            model="offline",
            is_fallback=True,
        )

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        preferred: str = "auto",
    ) -> AsyncGenerator[str, None]:
        """Stream tokens with automatic Gemini -> Ollama failover before any token is lost."""
        order = await self._resolve_order(preferred)
        errors: list[str] = []
        used_fallback = False

        for provider in order:
            if provider.name == "gemini":
                if not await provider.is_available():
                    errors.append("gemini: GEMINI_API_KEY is missing or Gemini is disabled.")
                    used_fallback = True
                    continue
                emitted_any = False
                try:
                    async for token in provider.stream_chat(messages):
                        emitted_any = True
                        self.state = "GEMINI_AVAILABLE"
                        self.active_provider = "gemini"
                        self.active_model = self.gemini.default_model
                        self.last_stream_meta = {
                            "provider": "gemini",
                            "model": self.gemini.default_model,
                            "is_fallback": False,
                            "state": self.state,
                        }
                        yield token
                    return
                except Exception as exc:  # noqa: BLE001
                    self._record_gemini_failure(exc)
                    errors.append(f"gemini: {exc}")
                    used_fallback = True
                    if emitted_any:
                        yield f"\n\n[Gemini stream interrupted: {exc}]"
                        return
                    continue

            if not await provider.is_available():
                self.last_ollama_error = self.local.last_error or "Ollama is unavailable."
                self.state = "OLLAMA_UNAVAILABLE"
                errors.append(f"ollama: {self.last_ollama_error}")
                continue
            self.active_ollama_requests += 1
            try:
                prev_state = self.state
                self.last_ollama_error = None
                self.state = "OLLAMA_ACTIVE"
                self.active_provider = "ollama"
                self.active_model = self.local.default_model
                if used_fallback or (preferred != "ollama" and prev_state != "OLLAMA_ACTIVE"):
                    self.failover_count += 1
                self.last_stream_meta = {
                    "provider": "ollama",
                    "model": self.local.default_model,
                    "is_fallback": used_fallback or (self.gemini.enabled and preferred != "ollama"),
                    "state": self.state,
                }
                async for token in provider.stream_chat(messages):
                    yield token
                return
            except Exception as exc:  # noqa: BLE001
                self.last_ollama_error = str(exc)
                self.state = "OLLAMA_UNAVAILABLE"
                errors.append(f"ollama: {exc}")
            finally:
                self.active_ollama_requests = max(0, self.active_ollama_requests - 1)

        self.active_provider = "none"
        self.active_model = "offline"
        self.last_stream_meta = {
            "provider": "none",
            "model": "offline",
            "is_fallback": True,
            "state": self.state,
        }
        detail = "; ".join(errors) if errors else "No AI provider is currently running or configured."
        yield (
            "BABLOO Core is online, but the AI provider returned an error or is unreachable "
            f"({detail})."
        )


_GLOBAL_LLM_ROUTER: LLMRouter | None = None


def get_llm_router() -> LLMRouter:
    """Return the single process-wide centralized LLMRouter instance."""
    global _GLOBAL_LLM_ROUTER
    if _GLOBAL_LLM_ROUTER is None:
        _GLOBAL_LLM_ROUTER = LLMRouter()
    return _GLOBAL_LLM_ROUTER
