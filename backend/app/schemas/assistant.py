"""HTTP schemas for the AI Assistant API (secrets are never included)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    tool_name: str | None = None
    tool_arguments: dict[str, Any] | None = None
    tool_result: dict[str, Any] | None = None
    provider: str | None = None
    model: str | None = None
    position: int
    created_at: datetime | None = None


class ConversationOut(BaseModel):
    id: str
    title: str
    dataset_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    message_count: int = 0


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
    total_messages: int


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=120)
    dataset_id: str | None = Field(default=None, max_length=64)


class ConversationUpdate(BaseModel):
    """PATCH payload: only provided fields change; ``dataset_id: null`` clears it."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=120)
    dataset_id: str | None = Field(default=None, max_length=64)


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=20000)


class AssistantReply(BaseModel):
    message: MessageOut
    tool_messages: list[MessageOut]
    provider: str
    model: str | None = None
    steps: int = 0


class AssistantSettingsOut(BaseModel):
    provider: str
    model: str
    base_url: str | None = None
    temperature: float
    max_tokens: int
    api_key_configured: bool
    api_key_source: str | None = None
    configured: bool
    updated_at: datetime | None = None


class AssistantSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str | None = Field(default=None, max_length=40)
    model: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=300)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)
    # Write-only. An empty string clears the stored key; it is never returned.
    api_key: str | None = Field(default=None, max_length=500)


class ProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(max_length=40)
    model: str = Field(min_length=1, max_length=120)
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=500)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=16, ge=1, le=256)


class ProviderTestResult(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: float | None = None
    reply: str | None = None
    error_code: str | None = None
    error_message: str | None = None
