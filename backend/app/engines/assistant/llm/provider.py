"""LLM provider protocol and typed provider errors.

Providers translate between the application's neutral message format and one
vendor API. Every failure mode the API can produce is represented by
``LLMError`` with a stable ``code`` so routes can map it to structured HTTP
errors without inspecting vendor payloads.
"""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from app.engines.assistant.llm.schemas import (
    LLMMessage,
    LLMResponse,
    LLMStreamEvent,
    ProviderConfig,
    ProviderInfo,
)

# Stable error codes shared with the HTTP layer.
PROVIDER_NOT_CONFIGURED = "provider_not_configured"
PROVIDER_AUTH = "provider_auth"
PROVIDER_RATE_LIMIT = "provider_rate_limit"
PROVIDER_TIMEOUT = "provider_timeout"
PROVIDER_UNAVAILABLE = "provider_unavailable"
PROVIDER_BAD_RESPONSE = "provider_bad_response"


class LLMError(RuntimeError):
    """A provider failure with a stable code and a user-facing message."""

    def __init__(
        self,
        message: str,
        *,
        code: str = PROVIDER_UNAVAILABLE,
        provider: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.provider = provider
        self.message = message


@runtime_checkable
class LLMProvider(Protocol):
    """Minimal provider contract used by the orchestrator."""

    name: str
    model: str

    def chat(self, messages: list[LLMMessage]) -> LLMResponse: ...

    def stream_chat(self, messages: list[LLMMessage]) -> Iterator[LLMStreamEvent]: ...

    def describe(self) -> ProviderInfo: ...


def require_configuration(config: ProviderConfig) -> None:
    """Raise a useful error when the provider cannot be used as configured."""
    if not config.model.strip():
        raise LLMError(
            "No model is configured for the assistant provider.",
            code=PROVIDER_NOT_CONFIGURED,
            provider=config.provider,
        )
    if config.provider in ("openai_compatible", "gemini") and not config.api_key:
        raise LLMError(
            f"The {config.provider} provider requires an API key.",
            code=PROVIDER_NOT_CONFIGURED,
            provider=config.provider,
        )
