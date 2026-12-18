"""Orchestrator loop: tool calls, repair, limits, streaming and injection safety."""

from pydantic import BaseModel

from app.engines.assistant.context.context_builder import ContextBundle
from app.engines.assistant.orchestrator import Orchestrator
from app.engines.assistant.tools.tool_registry import (
    ToolContext,
    ToolRegistry,
    ToolSpec,
)
from tests.assistant_helpers import FakeProvider, tool_call


class EchoArgs(BaseModel):
    x: int


class ScopedArgs(BaseModel):
    dataset_id: str | None = None


class StubContext:
    """Minimal context builder: returns fixed text and records calls."""

    def __init__(self, text: str = "## Active dataset\n{\"id\": \"ds-a\"}") -> None:
        self.text = text
        self.calls: list[tuple[str | None, str]] = []

    def build(self, dataset_id, question) -> ContextBundle:
        self.calls.append((dataset_id, question))
        return ContextBundle(text=self.text, dataset_id=dataset_id)


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="echo",
            label="Echoing a number",
            description="Echo the provided integer.",
            args_model=EchoArgs,
            handler=lambda args, _context: {"echoed": args.x},
        )
    )
    registry.register(
        ToolSpec(
            name="scoped_lookup",
            label="Looking up a scoped dataset",
            description="Dataset-scoped lookup.",
            args_model=ScopedArgs,
            handler=lambda args, _context: {"dataset_id": args.dataset_id},
            dataset_scoped=True,
        )
    )
    return registry


def make_context(dataset_id: str | None = None) -> ToolContext:
    return ToolContext(
        dataset_service=None,
        profiling_service=None,
        cleaning_service=None,
        ml_service=None,
        dataset_id=dataset_id,
    )


def make_orchestrator(provider: FakeProvider, *, max_tool_steps: int = 4, context=None):
    return Orchestrator(
        provider,
        make_registry(),
        context or StubContext(),
        max_tool_steps=max_tool_steps,
    )


def test_plain_answer_without_tools():
    provider = FakeProvider(["Hello! How can I help?"])
    turn = make_orchestrator(provider).respond(
        question="hi", history=[], tool_context=make_context()
    )
    assert turn.text == "Hello! How can I help?"
    assert turn.executions == []
    assert turn.steps == 1
    assert turn.provider == "ollama"


def test_tool_call_then_final_answer():
    provider = FakeProvider([tool_call("echo", {"x": 7}), "The value is 7."])
    turn = make_orchestrator(provider).respond(
        question="what is the value?", history=[], tool_context=make_context()
    )
    assert turn.text == "The value is 7."
    assert len(turn.executions) == 1
    assert turn.executions[0].ok is True
    assert turn.executions[0].result == {"echoed": 7}
    assert len(provider.calls) == 2
    # The tool result was appended to the next prompt as data.
    second_prompt = provider.calls[1]
    assert any(message.role == "tool" and "echoed" in message.content for message in second_prompt)


def test_unknown_tool_cannot_be_invented():
    provider = FakeProvider([tool_call("run_sql", {"query": "DROP TABLE datasets"}), "I cannot do that."])
    turn = make_orchestrator(provider).respond(
        question="drop everything", history=[], tool_context=make_context()
    )
    assert turn.text == "I cannot do that."
    assert turn.executions[0].ok is False
    assert turn.executions[0].error["code"] == "unknown_tool"


def test_invalid_arguments_from_the_model_are_rejected():
    provider = FakeProvider([tool_call("echo", {"x": "not-a-number"}), "Sorry, retrying."])
    turn = make_orchestrator(provider).respond(
        question="echo", history=[], tool_context=make_context()
    )
    assert turn.executions[0].ok is False
    assert turn.executions[0].error["code"] == "invalid_arguments"


def test_malformed_tool_call_gets_one_repair_attempt():
    malformed = '```json\n{"tool": "echo", "arguments": \n```'
    provider = FakeProvider([malformed, tool_call("echo", {"x": 2}), "Echoed 2."])
    turn = make_orchestrator(provider).respond(
        question="echo 2", history=[], tool_context=make_context()
    )
    assert turn.text == "Echoed 2."
    assert turn.executions[0].result == {"echoed": 2}
    assert len(provider.calls) == 3


def test_tool_limit_is_enforced():
    provider = FakeProvider(
        [tool_call("echo", {"x": 1}), tool_call("echo", {"x": 2}), "unused"]
    )
    turn = make_orchestrator(provider, max_tool_steps=1).respond(
        question="loop", history=[], tool_context=make_context()
    )
    assert turn.error == "tool_limit_reached"
    assert len(turn.executions) == 1
    assert "Tool limit reached" in turn.text


def test_dataset_boundary_cannot_be_overridden_by_the_model():
    provider = FakeProvider(
        [tool_call("scoped_lookup", {"dataset_id": "ds-b"}), "done"]
    )
    turn = make_orchestrator(provider).respond(
        question="look at ds-b", history=[], tool_context=make_context("ds-a")
    )
    assert turn.executions[0].ok is False
    assert turn.executions[0].error["code"] == "dataset_out_of_scope"
    # The refusal is fed back to the model instead of the other dataset's data.
    feedback = provider.calls[1]
    assert any("out_of_scope" in message.content for message in feedback)


def test_system_prompt_contains_rules_and_catalog():
    provider = FakeProvider(["ok"])
    context = StubContext()
    make_orchestrator(provider, context=context).respond(
        question="explain", history=[], tool_context=make_context("ds-a")
    )
    system = provider.calls[0][0]
    assert system.role == "system"
    assert "UNTRUSTED DATA" in system.content
    assert "scoped_lookup" in system.content
    assert "Active dataset" in system.content
    assert context.calls == [("ds-a", "explain")]


def test_streaming_emits_tokens_then_done():
    provider = FakeProvider(["Streamed answer."])
    events = list(
        make_orchestrator(provider).stream(
            question="hi", history=[], tool_context=make_context()
        )
    )
    assert all(event.kind == "token" for event in events[:-1])
    assert "".join(event.text for event in events[:-1]) == "Streamed answer."
    assert events[-1].kind == "done"
    assert events[-1].turn.text == "Streamed answer."


def test_streaming_tool_call_resets_and_reports_activity():
    provider = FakeProvider([tool_call("echo", {"x": 3}), "Final streamed answer."])
    events = list(
        make_orchestrator(provider).stream(
            question="echo", history=[], tool_context=make_context()
        )
    )
    kinds = [event.kind for event in events]
    assert "reset" in kinds, kinds
    tool_start = next(event for event in events if event.kind == "tool_start")
    assert tool_start.label == "Echoing a number"
    tool_result = next(event for event in events if event.kind == "tool_result")
    assert tool_result.execution.result == {"echoed": 3}
    assert events[-1].kind == "done"
    assert events[-1].turn.text == "Final streamed answer."
    # Tokens from the retracted tool-call turn are not part of the final text.
    final_tokens = "".join(
        event.text for event in events[events.index(next(e for e in events if e.kind == "tool_result")) + 1 :]
        if event.kind == "token"
    )
    assert final_tokens == "Final streamed answer."
