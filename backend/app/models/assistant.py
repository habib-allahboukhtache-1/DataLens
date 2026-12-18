"""Domain models for assistant conversations, messages and settings."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

MESSAGE_ROLES = ("user", "assistant", "tool", "error")


@dataclass
class ConversationRecord:
    id: str
    title: str
    dataset_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    owner_id: str | None = None


@dataclass
class MessageRecord:
    id: str
    conversation_id: str
    role: str
    content: str
    position: int = 0
    tool_name: str | None = None
    tool_arguments: dict[str, Any] | None = None
    tool_result: dict[str, Any] | None = None
    provider: str | None = None
    model: str | None = None
    created_at: datetime | None = None


@dataclass
class AssistantSettingsRecord:
    provider: str = "ollama"
    model: str = ""
    base_url: str | None = None
    temperature: float = 0.2
    max_tokens: int = 1024
    updated_at: datetime | None = None
    # Account these settings belong to ("legacy" for pre-multi-user rows).
    user_id: str = "local"
