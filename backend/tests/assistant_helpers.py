"""Shared fakes and builders for assistant tests (no network, no paid APIs)."""

from collections.abc import Iterator
from typing import Any

import httpx

from app.engines.assistant.llm.schemas import (
    LLMMessage,
    LLMResponse,
    LLMStreamEvent,
    ProviderInfo,
)


class FakeProvider:
    """Scripted provider: each call consumes the next response text."""

    name = "ollama"
    model = "fake-model"

    def __init__(self, script: list[str] | None = None) -> None:
        self.script: list[str] = list(script or [])
        self.calls: list[list[LLMMessage]] = []
        self.stream_calls: list[list[LLMMessage]] = []

    def _next(self) -> str:
        return self.script.pop(0) if self.script else "No scripted response."

    def chat(self, messages: list[LLMMessage]) -> LLMResponse:
        self.calls.append(list(messages))
        return LLMResponse(text=self._next(), provider=self.name, model=self.model)

    def stream_chat(self, messages: list[LLMMessage]) -> Iterator[LLMStreamEvent]:
        self.stream_calls.append(list(messages))
        text = self._next()
        for index in range(0, len(text), 8):
            yield LLMStreamEvent(kind="token", text=text[index : index + 8])
        yield LLMStreamEvent(
            kind="done",
            response=LLMResponse(text=text, provider=self.name, model=self.model),
        )

    def describe(self) -> ProviderInfo:
        return ProviderInfo(
            name="ollama",
            label="Fake",
            description="Fake provider for tests",
            requires_api_key=False,
            supports_streaming=True,
        )


class FailingProvider(FakeProvider):
    """Provider that raises on use (simulates an upstream failure)."""

    def __init__(self, error: Exception) -> None:
        super().__init__([])
        self.error = error

    def chat(self, messages: list[LLMMessage]) -> LLMResponse:
        raise self.error

    def stream_chat(self, messages: list[LLMMessage]) -> Iterator[LLMStreamEvent]:
        raise self.error
        yield  # pragma: no cover - keeps the return type an iterator


def install_fake_provider(client, provider: FakeProvider) -> FakeProvider:
    """Point the running app's assistant service at a fake provider (test seam)."""
    client.app.state.assistant_service._provider_factory = lambda _config: provider
    return provider


def mock_http_client(handler) -> httpx.Client:
    """httpx client backed by a MockTransport handler (request -> Response)."""
    return httpx.Client(transport=httpx.MockTransport(handler))


def tool_call(tool: str, arguments: dict[str, Any] | None = None) -> str:
    import json

    return "```json\n" + json.dumps({"tool": tool, "arguments": arguments or {}}) + "\n```"


def sse_frames(text: str) -> list[tuple[str, str]]:
    """Parse SSE frames from a streamed response body into (event, data)."""
    frames: list[tuple[str, str]] = []
    for block in text.split("\n\n"):
        if not block.strip():
            continue
        event = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        frames.append((event, "\n".join(data_lines)))
    return frames
