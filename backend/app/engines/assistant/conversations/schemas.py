"""Conversation-to-prompt mapping and server-sent event framing."""

import json
from typing import Any

from app.engines.assistant.llm.schemas import LLMMessage
from app.engines.assistant.safety.validators import frame_tool_result
from app.models.assistant import MessageRecord


def history_messages(records: list[MessageRecord]) -> list[LLMMessage]:
    """Map stored conversation messages to provider messages.

    Tool results are re-framed as untrusted data on every replay so a stored
    dataset cell can never become an instruction later.
    """
    messages: list[LLMMessage] = []
    for record in records:
        if record.role in ("user", "assistant"):
            messages.append(
                LLMMessage(
                    role="user" if record.role == "user" else "assistant",
                    content=record.content,
                )
            )
        elif record.role == "tool":
            try:
                payload = json.loads(record.content)
            except ValueError:
                payload = {"summary": record.content}
            messages.append(
                LLMMessage(
                    role="tool",
                    content=frame_tool_result(record.tool_name or "tool", payload),
                )
            )
        elif record.role == "error":
            # Previous failures are context, not user/assistant turns.
            messages.append(
                LLMMessage(
                    role="assistant",
                    content=f"[previous assistant error: {record.content}]",
                )
            )
    return messages


def sse_event(event: str, data: dict[str, Any]) -> str:
    """Format one server-sent event frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
