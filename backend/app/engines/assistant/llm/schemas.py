"""Provider-neutral LLM schemas.

Secrets are handled specially: ``ProviderConfig.api_key`` is excluded from
serialization, so it can never leak into an API response or a log line that
dumps the model.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

ProviderName = Literal["openai_compatible", "ollama", "gemini"]
MessageRole = Literal["system", "user", "assistant", "tool"]


class LLMMessage(BaseModel):
    role: MessageRole
    content: str


class ProviderConfig(BaseModel):
    provider: ProviderName = "ollama"
    model: str = ""
    base_url: str | None = None
    # Never serialized: repr/json dumps show nothing for the key.
    api_key: str | None = Field(default=None, exclude=True, repr=False)
    temperature: float = 0.2
    max_tokens: int = 1024
    timeout_seconds: float = 60.0

    @field_validator("temperature")
    @classmethod
    def _temperature_range(cls, value: float) -> float:
        if not 0.0 <= value <= 2.0:
            raise ValueError("Temperature must be between 0 and 2.")
        return value

    @field_validator("max_tokens")
    @classmethod
    def _max_tokens_range(cls, value: int) -> int:
        if not 1 <= value <= 8192:
            raise ValueError("Max tokens must be between 1 and 8192.")
        return value

    def public(self) -> "ProviderConfigPublic":
        return ProviderConfigPublic(
            provider=self.provider,
            model=self.model,
            base_url=self.base_url,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout_seconds=self.timeout_seconds,
            api_key_configured=bool(self.api_key),
        )


class ProviderConfigPublic(BaseModel):
    """Provider configuration as exposed to clients (never the key itself)."""

    provider: ProviderName
    model: str
    base_url: str | None = None
    temperature: float = 0.2
    max_tokens: int = 1024
    timeout_seconds: float = 60.0
    api_key_configured: bool = False


class ProviderInfo(BaseModel):
    name: ProviderName
    label: str
    description: str
    requires_api_key: bool
    supports_streaming: bool
    default_base_url: str | None = None
    default_model: str | None = None


class ProviderStatus(BaseModel):
    provider: ProviderName
    configured: bool
    api_key_configured: bool = False
    model: str | None = None
    base_url: str | None = None
    detail: str | None = None


class LLMUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMResponse(BaseModel):
    text: str
    provider: str
    model: str | None = None
    finish_reason: str | None = None
    usage: LLMUsage | None = None


class LLMStreamEvent(BaseModel):
    """One incremental provider event: a text delta or the final response."""

    kind: Literal["token", "done"]
    text: str = ""
    response: LLMResponse | None = None
