"""Pydantic v2 API schemas for BABLOO v1 endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class PairInitRequest(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=120)
    platform: Literal["windows", "android", "ios", "web"]
    requested_scopes: list[str] = Field(default_factory=list)


class PairInitResponse(BaseModel):
    code: str
    expires_at: datetime
    requested_scopes: list[str]


class PairCompleteRequest(BaseModel):
    code: str = Field(..., min_length=4, max_length=32)
    capabilities: list[str] = Field(default_factory=list)


class PairCompleteResponse(BaseModel):
    device_id: str
    name: str
    platform: str
    granted_scopes: list[str]
    access_token: str
    token_type: str = "bearer"


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default", max_length=64)
    target_device_id: str | None = None
    preferred_provider: Literal["auto", "ollama", "cloud"] = "auto"
    preferred_language: Literal["auto", "ta", "ml", "te", "kn", "hi", "tanglish", "en"] = "auto"
    request_id: str | None = Field(default=None, max_length=64)


class VoiceSpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    language: str = Field(default="en-IN", max_length=16)
    rate: float = Field(default=1.0, ge=0.5, le=2.0)
    voice_override: str | None = Field(default=None, max_length=120)
    use_cloud: bool | None = None


class CommandResponse(BaseModel):
    command_id: str
    status: str
    response_type: str
    action_executed: bool
    verified: bool
    requires_confirmation: bool
    confirmation_id: str | None = None
    reply_text: str
    language: str
    provider: str | None = None
    model: str | None = None
    plan: dict[str, Any] = Field(default_factory=dict)
    evidence: dict[str, Any] = Field(default_factory=dict)


class ConfirmationResolveRequest(BaseModel):
    decision: Literal["approve", "deny"]
    reason: str | None = Field(default=None, max_length=500)


class MemoryCreateRequest(BaseModel):
    key: str = Field(..., min_length=1, max_length=160)
    content: str = Field(..., min_length=1, max_length=8000)
    scope: str = Field(default="global", max_length=64)
    category: str = Field(default="fact", max_length=64)
    tags: list[str] = Field(default_factory=list)
    retention_policy: Literal["persistent", "session"] = "persistent"


class MemoryResponse(BaseModel):
    id: str
    scope: str
    category: str
    key: str
    content: str
    tags: list[str]
    retention_policy: str
    created_at: datetime
    updated_at: datetime


class ScopeUpdateRequest(BaseModel):
    granted_scopes: list[str]


class PermissionStateItem(BaseModel):
    permission_key: str
    status: Literal["granted", "denied", "restricted", "not_applicable"]
    rationale: str = ""


class PermissionSyncRequest(BaseModel):
    permissions: list[PermissionStateItem]


class MobileNotificationItem(BaseModel):
    notification_key: str
    package_name: str
    app_name: str
    sender: str
    preview: str
    can_reply: bool = False


class MobileNotificationSyncRequest(BaseModel):
    notifications: list[MobileNotificationItem]


class MobileAppItem(BaseModel):
    package_or_scheme: str
    display_name: str
    is_supported_priority: bool = False


class MobileAppSyncRequest(BaseModel):
    apps: list[MobileAppItem]


class AutonomyUpdateRequest(BaseModel):
    mode: Literal["supervised", "trusted_autonomy", "full_autonomy"] | None = None
    no_prompt_mode: bool | None = None
    allow_low_risk_auto: bool | None = None
    allow_medium_risk_auto: bool | None = None
    allow_high_risk_auto: bool | None = None
    trusted_actions: list[str] | None = None
    trusted_apps: list[str] | None = None


class AgentTaskCreateRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=2000)
    target_device_id: str | None = None
    allow_duplicate: bool = False
    execute: bool = True
