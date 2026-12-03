"""Google Gemini AI Brain powered by the official google-genai SDK."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
import logging
import time
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.config import Settings, get_settings

logger = logging.getLogger("babloo.gemini")


class GeminiError(RuntimeError):
    """Base error for Gemini API failures (never contains raw API keys)."""


class GeminiConfigError(GeminiError):
    """Raised when Gemini is disabled or GEMINI_API_KEY is missing."""


class GeminiAuthError(GeminiError):
    """Raised when GEMINI_API_KEY is invalid or unauthorized."""


class GeminiQuotaError(GeminiError):
    """Raised when Gemini rate limits or quota limits are exceeded."""


class GeminiRateLimitError(GeminiQuotaError):
    """Raised when Gemini returns a transient rate-limit error."""


class GeminiServerError(GeminiError):
    """Raised when Gemini returns a temporary 5xx server error."""


class GeminiNetworkError(GeminiError):
    """Raised when Gemini is unreachable or times out."""


def classify_gemini_exception(exc: Exception) -> GeminiError:
    """Map google-genai and transport exceptions to safe, actionable errors."""
    if isinstance(exc, GeminiError):
        return exc
    if isinstance(exc, asyncio.TimeoutError | TimeoutError | httpx.TimeoutException):
        return GeminiNetworkError("Gemini API request timed out.")
    if isinstance(exc, httpx.HTTPError | OSError):
        return GeminiNetworkError("Network error communicating with Gemini API.")
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        msg = str(getattr(exc, "message", "") or exc)
        lower = msg.lower()
        if code in (401, 403) or "api key not valid" in lower or "api_key_invalid" in lower:
            return GeminiAuthError("Invalid or unauthorized GEMINI_API_KEY.")
        if code == 429 or "quota" in lower or "resource_exhausted" in lower or "quota_exceeded" in lower:
            if "rate limit" in lower and "quota" not in lower and "resource_exhausted" not in lower:
                return GeminiRateLimitError("Gemini API rate limit exceeded.")
            return GeminiQuotaError("Gemini API quota exhausted (HTTP 429 / RESOURCE_EXHAUSTED).")
        if code in (500, 502, 503, 504) or "unavailable" in lower or "internal" in lower:
            return GeminiServerError(f"Gemini temporary server error ({code}).")
        return GeminiError(f"Gemini API error ({code}): {msg[:200]}")
    lower = str(exc).lower()
    if "api key" in lower or "api_key_invalid" in lower or "401" in lower or "403" in lower:
        return GeminiAuthError("Invalid or unauthorized GEMINI_API_KEY.")
    if "429" in lower or "quota" in lower or "resource_exhausted" in lower or "quota_exceeded" in lower or "rate limit" in lower:
        if "rate limit" in lower and "quota" not in lower and "resource_exhausted" not in lower:
            return GeminiRateLimitError("Gemini API rate limit exceeded.")
        return GeminiQuotaError("Gemini API quota exhausted (429 / RESOURCE_EXHAUSTED).")
    if any(code in lower for code in ("500", "502", "503", "504", "service unavailable")):
        return GeminiServerError(f"Gemini temporary server error: {str(exc)[:160]}")
    return GeminiError(f"Gemini request failed: {str(exc)[:200]}")


def _build_babloo_function_declarations() -> list[types.FunctionDeclaration]:
    """Strict function declarations mapping Gemini intent to BABLOO's allowlisted tools."""
    return [
        types.FunctionDeclaration(
            name="open_application",
            description="Open an approved Windows application or website (e.g. youtube, chrome, notepad, calculator, vscode, windows settings).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "app_name": types.Schema(
                        type=types.Type.STRING,
                        description="Canonical app or website name such as youtube, chrome, notepad, calculator, vscode.",
                    ),
                },
                required=["app_name"],
            ),
        ),
        types.FunctionDeclaration(
            name="open_file_explorer",
            description="Open Windows File Explorer.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={},
            ),
        ),
        types.FunctionDeclaration(
            name="search_web",
            description="Search Google/web for a query and optionally summarize results.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING, description="Search query."),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="search_youtube",
            description="Search YouTube for songs, music, or videos.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING, description="YouTube search query."),
                    "auto_play_named_song": types.Schema(
                        type=types.Type.BOOLEAN,
                        description="True only if the user requested a specific named song to play.",
                    ),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="play_media",
            description="Control local media playback (play_pause, next, previous, stop, volume_up, volume_down, mute).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "command": types.Schema(
                        type=types.Type.STRING,
                        description="One of: play_pause, next, previous, stop, volume_up, volume_down, mute.",
                    ),
                },
                required=["command"],
            ),
        ),
        types.FunctionDeclaration(
            name="create_folder",
            description="Create a folder inside user-permitted Documents/Desktop/Downloads directories.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "path": types.Schema(
                        type=types.Type.STRING,
                        description="Folder path such as Documents/MyFolder.",
                    ),
                },
                required=["path"],
            ),
        ),
        types.FunctionDeclaration(
            name="read_system_telemetry",
            description="Read Windows laptop battery, CPU, RAM, and system status.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={},
            ),
        ),
    ]


def _messages_to_gemini_contents(
    messages: list[dict[str, str]],
) -> tuple[str | None, list[types.Content]]:
    """Convert OpenAI-style chat messages to Gemini system_instruction + Content list."""
    system_parts: list[str] = []
    contents: list[types.Content] = []
    for msg in messages:
        role = msg.get("role", "user")
        text = msg.get("content", "")
        if not text:
            continue
        if role == "system":
            system_parts.append(text)
        elif role == "assistant":
            contents.append(types.Content(role="model", parts=[types.Part.from_text(text=text)]))
        else:
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=text)]))
    system_instruction = "\n\n".join(system_parts) if system_parts else None
    if not contents:
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text="Continue.")]))
    return system_instruction, contents


class GeminiProvider:
    """Primary Gemini AI Brain provider using google-genai."""

    name = "gemini"

    def __init__(self, settings: Settings) -> None:
        self.api_key = (settings.gemini_api_key or "").strip()
        self.default_model = settings.gemini_text_model
        self.live_model = settings.gemini_live_model
        self.timeout = settings.gemini_timeout_seconds
        self.max_retries = max(0, int(getattr(settings, "gemini_max_retries", 1)))
        self.enabled = bool(settings.gemini_enabled and self.api_key)
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise GeminiConfigError("GEMINI_API_KEY is not configured in backend/.env.")
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    async def is_available(self) -> bool:
        return self.enabled

    async def check_health(self) -> dict[str, Any]:
        """Validate the configured GEMINI_API_KEY and text model without exposing the key."""
        if not self.enabled:
            return {
                "enabled": False,
                "connected": False,
                "model": self.default_model,
                "live_model": self.live_model,
                "error": "GEMINI_API_KEY is missing or Gemini is disabled.",
            }
        try:
            client = self._get_client()
            model_info = await asyncio.wait_for(
                client.aio.models.get(model=self.default_model),
                timeout=10.0,
            )
            return {
                "enabled": True,
                "connected": True,
                "model": getattr(model_info, "name", self.default_model),
                "live_model": self.live_model,
                "error": None,
            }
        except Exception as exc:
            err = classify_gemini_exception(exc)
            return {
                "enabled": True,
                "connected": False,
                "model": self.default_model,
                "live_model": self.live_model,
                "error": str(err),
            }

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
    ) -> dict[str, str]:
        """Generate a complete multilingual response from Gemini with safe transient retry."""
        if not self.enabled:
            raise GeminiConfigError("Gemini provider is disabled or missing GEMINI_API_KEY.")
        chosen_model = model or self.default_model
        system_instruction, contents = _messages_to_gemini_contents(messages)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.4,
        )
        last_err: GeminiError | None = None
        for attempt in range(self.max_retries + 1):
            started = time.monotonic()
            try:
                client = self._get_client()
                resp = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=chosen_model,
                        contents=contents,
                        config=config,
                    ),
                    timeout=self.timeout,
                )
                latency_ms = int((time.monotonic() - started) * 1000)
                logger.info("gemini.chat.ok model=%s attempt=%d latency_ms=%d", chosen_model, attempt + 1, latency_ms)
                return {
                    "text": (resp.text or "").strip(),
                    "provider": self.name,
                    "model": chosen_model,
                }
            except Exception as exc:
                classified = classify_gemini_exception(exc)
                last_err = classified
                logger.warning(
                    "gemini.chat.error model=%s attempt=%d err_type=%s",
                    chosen_model,
                    attempt + 1,
                    type(classified).__name__,
                )
                if isinstance(classified, GeminiNetworkError) and attempt < self.max_retries:
                    await asyncio.sleep(0.4)
                    continue
                raise classified from exc
        assert last_err is not None
        raise last_err

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream response tokens from Gemini."""
        if not self.enabled:
            raise GeminiConfigError("Gemini provider is disabled or missing GEMINI_API_KEY.")
        chosen_model = model or self.default_model
        system_instruction, contents = _messages_to_gemini_contents(messages)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.4,
        )
        try:
            client = self._get_client()
            stream = await asyncio.wait_for(
                client.aio.models.generate_content_stream(
                    model=chosen_model,
                    contents=contents,
                    config=config,
                ),
                timeout=self.timeout,
            )
            aiter = stream.__aiter__()
            while True:
                try:
                    chunk = await asyncio.wait_for(anext(aiter), timeout=self.timeout)
                except StopAsyncIteration:
                    break
                token = getattr(chunk, "text", None)
                if token:
                    yield token
        except Exception as exc:
            raise classify_gemini_exception(exc) from exc

    async def plan_agent_tools(
        self,
        goal: str,
        *,
        language: str = "auto",
    ) -> list[dict[str, Any]]:
        """Use Gemini Function Calling to produce structured BABLOO tool requests."""
        if not self.enabled:
            raise GeminiConfigError("Gemini provider is disabled or missing GEMINI_API_KEY.")
        system_instruction = (
            "You are BABLOO's multilingual autonomous task planner. "
            "Understand commands in English, Tamil, Tanglish, Malayalam, Telugu, and Kannada. "
            "Map executable desktop/system requests ONLY to the declared functions. "
            "For YouTube song/music requests, call search_youtube with a clean search query. "
            "For File Explorer, call open_file_explorer. "
            "If the request is purely conversational, do not call any function."
        )
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[types.Tool(function_declarations=_build_babloo_function_declarations())],
            temperature=0.1,
        )
        try:
            client = self._get_client()
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=self.default_model,
                    contents=f"User language hint: {language}\nUser request: {goal}",
                    config=config,
                ),
                timeout=self.timeout,
            )
            calls: list[dict[str, Any]] = []
            for fc in resp.function_calls or []:
                calls.append(
                    {
                        "name": fc.name,
                        "args": dict(fc.args or {}),
                    }
                )
            return calls
        except Exception as exc:
            raise classify_gemini_exception(exc) from exc
