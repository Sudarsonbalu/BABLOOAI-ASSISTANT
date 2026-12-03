"""Centralized configuration for BABLOO backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_prefix="BABLOO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "production"] = "development"
    app_name: str = "BABLOO"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    # Security
    jwt_secret: str = Field(
        default="dev-only-insecure-secret-change-in-production-32bytes",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30
    vault_master_key: str = Field(
        default="dev-only-vault-key-change-in-production-32bytes",
        min_length=16,
    )

    # Database (SQLite by default, PostgreSQL-compatible via SQLAlchemy async)
    database_url: str = "sqlite+aiosqlite:///./data/babloo.db"

    # AI Providers
    ai_provider: Literal["gemini", "ollama", "auto"] = Field(
        default="gemini",
        validation_alias=AliasChoices("AI_PROVIDER", "BABLOO_AI_PROVIDER"),
    )
    voice_provider: Literal["gemini", "edge_tts"] = Field(
        default="gemini",
        validation_alias=AliasChoices("VOICE_PROVIDER", "BABLOO_VOICE_PROVIDER"),
    )

    gemini_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("GEMINI_ENABLED", "BABLOO_GEMINI_ENABLED"),
    )
    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "BABLOO_GEMINI_API_KEY"),
    )
    gemini_text_model: str = Field(
        default="gemini-2.5-flash",
        validation_alias=AliasChoices("GEMINI_TEXT_MODEL", "BABLOO_GEMINI_TEXT_MODEL"),
    )
    gemini_live_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("GEMINI_LIVE_ENABLED", "BABLOO_GEMINI_LIVE_ENABLED"),
    )
    gemini_live_model: str = Field(
        default="gemini-2.5-flash-native-audio-preview-12-2025",
        validation_alias=AliasChoices("GEMINI_LIVE_MODEL", "BABLOO_GEMINI_LIVE_MODEL"),
    )
    gemini_voice_mode: Literal["live", "tts"] = Field(
        default="live",
        validation_alias=AliasChoices("GEMINI_VOICE_MODE", "BABLOO_GEMINI_VOICE_MODE"),
    )
    gemini_timeout_seconds: float = 30.0
    gemini_max_retries: int = 1
    voice_silence_timeout_ms: int = 1600
    voice_vad_prefix_padding_ms: int = 300

    # Autonomous Knowledge Intelligence System
    knowledge_enabled: bool = True
    knowledge_scheduler_enabled: bool = True
    knowledge_daily_request_budget: int = 120
    knowledge_fetch_timeout_seconds: float = 10.0
    knowledge_default_review_days: int = 14
    knowledge_max_sources_per_topic: int = 4

    ollama_enabled: bool = True
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: float = 90.0

    cloud_llm_enabled: bool = False
    cloud_llm_provider: str = "openai_compatible"
    cloud_llm_base_url: str = "https://api.openai.com/v1"
    cloud_llm_model: str = "gpt-4o-mini"
    cloud_llm_api_key: str = ""
    cloud_llm_timeout_seconds: float = 30.0

    # Multilingual Voice (TTS & STT)
    cloud_tts_enabled: bool = True
    tts_provider: Literal["auto", "azure", "edge_tts", "windows_only"] = "auto"
    tts_prefer_male: bool = True
    azure_speech_key: str = ""
    azure_speech_region: str = ""
    stt_model_size: str = "small"

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ]
    )

    def ensure_data_dir(self) -> None:
        """Create local SQLite data directory if using a relative SQLite path."""
        if self.database_url.startswith("sqlite"):
            Path("data").mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


