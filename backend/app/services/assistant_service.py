"""AI Assistant use cases: provider settings, conversations and chat.

The LLM never receives raw datasets and never gets free-form backend access:
every number it can see comes from a validated tool that delegates to the
existing DataLens services. Provider output is untrusted input.
"""

import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

from app.core.config import Settings
from app.core.context import current_owner_id
from app.core.errors import ApiError
from app.engines.assistant.context.context_builder import ContextBuilder
from app.engines.assistant.conversations.schemas import history_messages, sse_event
from app.engines.assistant.llm.provider import (
    PROVIDER_NOT_CONFIGURED,
    PROVIDER_TIMEOUT,
    LLMError,
    LLMProvider,
)
from app.engines.assistant.llm.providers import build_provider, provider_infos
from app.engines.assistant.llm.schemas import (
    LLMMessage,
    ProviderConfig,
    ProviderInfo,
)
from app.engines.assistant.llm.urls import ProviderUrlError, validate_provider_base_url
from app.engines.assistant.orchestrator import AssistantTurn, Orchestrator
from app.engines.assistant.safety.validators import clean_message
from app.engines.assistant.tools.tool_registry import ToolContext, ToolExecution, ToolRegistry
from app.models.assistant import AssistantSettingsRecord, ConversationRecord, MessageRecord
from app.repositories.assistant_repository import AssistantRepository
from app.schemas.assistant import (
    AssistantReply,
    AssistantSettingsOut,
    AssistantSettingsUpdate,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageOut,
    ProviderTestRequest,
    ProviderTestResult,
)
from app.services.assistant_secrets import AssistantSecretStore

logger = logging.getLogger("datalens.assistant")

PROVIDER_NAMES = ("openai_compatible", "ollama", "gemini")
DEFAULT_TITLE = "New conversation"


def _api_error(exc: LLMError) -> ApiError:
    if exc.code == PROVIDER_NOT_CONFIGURED:
        return ApiError(400, exc.code, exc.message)
    if exc.code == PROVIDER_TIMEOUT:
        return ApiError(504, exc.code, exc.message)
    return ApiError(502, exc.code, exc.message)


class AssistantService:
    def __init__(
        self,
        *,
        settings: Settings,
        repository: AssistantRepository,
        secrets: AssistantSecretStore,
        registry: ToolRegistry,
        context_builder: ContextBuilder,
        dataset_service: Any,
        profiling_service: Any,
        cleaning_service: Any,
        ml_service: Any,
        provider_factory: Callable[[ProviderConfig], LLMProvider] = build_provider,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._secrets = secrets
        self._registry = registry
        self._context = context_builder
        self._datasets = dataset_service
        self._profiling = profiling_service
        self._cleaning = cleaning_service
        self._ml = ml_service
        self._provider_factory = provider_factory

    # ------------------------------------------------------------------ config
    def _user_id(self) -> str:
        """Owner of the current request; 'local' when auth is disabled."""
        return current_owner_id() or "local"

    def _stored_settings(self) -> AssistantSettingsRecord:
        user_id = self._user_id()
        stored = self._repo.get_settings(user_id)
        if stored is None:
            # Fall back to settings saved before multi-user support.
            stored = self._repo.get_settings("legacy")
        if stored is not None:
            return stored
        return AssistantSettingsRecord(
            provider=self._settings.assistant_default_provider,
            model=self._settings.assistant_default_model,
            base_url=self._settings.assistant_default_base_url,
            user_id=user_id,
        )

    def _provider_config(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        api_key: str | None = None,
    ) -> ProviderConfig:
        stored = self._stored_settings()
        resolved_provider = provider or stored.provider
        key = api_key if api_key is not None else self._secrets.get(self._user_id())
        resolved_base_url = self._validated_base_url(
            base_url if base_url is not None else stored.base_url
        )
        return ProviderConfig(
            provider=resolved_provider,  # type: ignore[arg-type]
            model=model if model is not None else stored.model,
            base_url=resolved_base_url,
            api_key=None if resolved_provider == "ollama" else key,
            temperature=temperature if temperature is not None else stored.temperature,
            max_tokens=max_tokens if max_tokens is not None else stored.max_tokens,
            timeout_seconds=self._settings.assistant_timeout_seconds,
        )

    def _validated_base_url(self, url: str | None) -> str | None:
        try:
            return validate_provider_base_url(
                url,
                allow_private=self._settings.assistant_allow_private_provider_urls,
            )
        except ProviderUrlError as exc:
            raise ApiError(422, "invalid_provider_url", str(exc)) from exc

    def _build_provider(self, config: ProviderConfig) -> LLMProvider:
        return self._provider_factory(config)

    def list_providers(self) -> list[ProviderInfo]:
        return provider_infos()

    def get_settings(self) -> AssistantSettingsOut:
        stored = self._stored_settings()
        key = self._secrets.get(self._user_id())
        return AssistantSettingsOut(
            provider=stored.provider,
            model=stored.model,
            base_url=stored.base_url,
            temperature=stored.temperature,
            max_tokens=stored.max_tokens,
            api_key_configured=bool(key),
            api_key_source=self._secrets.source(self._user_id()),
            configured=bool(stored.model.strip())
            and (stored.provider == "ollama" or bool(key)),
            updated_at=stored.updated_at,
        )

    def update_settings(self, payload: AssistantSettingsUpdate) -> AssistantSettingsOut:
        stored = self._stored_settings()
        if payload.provider is not None:
            if payload.provider not in PROVIDER_NAMES:
                raise ApiError(
                    422,
                    "invalid_provider",
                    f"Unknown provider '{payload.provider}'. Supported: {', '.join(PROVIDER_NAMES)}.",
                )
            stored.provider = payload.provider
        if payload.model is not None:
            stored.model = payload.model.strip()
        # Distinguish "not provided" from an explicit null (clear the URL).
        if "base_url" in payload.model_fields_set:
            stored.base_url = self._validated_base_url(payload.base_url)
        if payload.temperature is not None:
            stored.temperature = payload.temperature
        if payload.max_tokens is not None:
            stored.max_tokens = payload.max_tokens
        stored.user_id = self._user_id()
        self._repo.save_settings(stored)
        if payload.api_key is not None:
            if payload.api_key.strip():
                self._secrets.set(self._user_id(), payload.api_key.strip())
            else:
                self._secrets.clear(self._user_id())
        return self.get_settings()

    def test_provider(self, payload: ProviderTestRequest) -> ProviderTestResult:
        if payload.provider not in PROVIDER_NAMES:
            raise ApiError(422, "invalid_provider", f"Unknown provider '{payload.provider}'.")
        config = self._provider_config(
            provider=payload.provider,
            model=payload.model,
            base_url=payload.base_url,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
            api_key=payload.api_key,
        )
        try:
            provider = self._build_provider(config)
        except LLMError as exc:
            return ProviderTestResult(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                error_code=exc.code,
                error_message=exc.message,
            )
        started = time.perf_counter()
        try:
            response = provider.chat(
                [LLMMessage(role="user", content="Reply with the single word: ok")]
            )
        except LLMError as exc:
            return ProviderTestResult(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                error_code=exc.code,
                error_message=exc.message,
            )
        except Exception as exc:
            logger.exception("Provider test failed")
            return ProviderTestResult(
                ok=False,
                provider=payload.provider,
                model=payload.model,
                error_code="provider_unavailable",
                error_message=f"The provider failed unexpectedly ({exc.__class__.__name__}).",
            )
        latency = (time.perf_counter() - started) * 1000
        return ProviderTestResult(
            ok=True,
            provider=payload.provider,
            model=response.model or payload.model,
            latency_ms=round(latency, 1),
            reply=(response.text or "").strip()[:200],
        )

    def list_tools(self) -> list[dict[str, Any]]:
        return self._registry.catalog()

    # ----------------------------------------------------------- conversations
    def _get_or_404(self, conversation_id: str) -> ConversationRecord:
        record = self._repo.get_conversation(conversation_id)
        if record is None:
            raise ApiError(404, "conversation_not_found", "Conversation not found.")
        return record

    def _conversation_out(self, record: ConversationRecord, message_count: int = 0) -> ConversationOut:
        return ConversationOut(
            id=record.id,
            title=record.title,
            dataset_id=record.dataset_id,
            created_at=record.created_at,
            updated_at=record.updated_at,
            message_count=message_count,
        )

    @staticmethod
    def _message_out(record: MessageRecord) -> MessageOut:
        return MessageOut(
            id=record.id,
            role=record.role,
            content=record.content,
            tool_name=record.tool_name,
            tool_arguments=record.tool_arguments,
            tool_result=record.tool_result,
            provider=record.provider,
            model=record.model,
            position=record.position,
            created_at=record.created_at,
        )

    def create_conversation(self, payload: ConversationCreate) -> ConversationOut:
        if payload.dataset_id:
            self._datasets.get_dataset(payload.dataset_id)  # 404 when unknown
        title = (payload.title or "").strip() or DEFAULT_TITLE
        record = ConversationRecord(
            id=str(uuid.uuid4()), title=title[:120], dataset_id=payload.dataset_id
        )
        return self._conversation_out(self._repo.create_conversation(record))

    def list_conversations(
        self, dataset_id: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[ConversationOut]:
        records = self._repo.list_conversations(limit=limit, offset=offset, dataset_id=dataset_id)
        return [
            self._conversation_out(record, self._repo.count_messages(record.id))
            for record in records
        ]

    def get_conversation(
        self, conversation_id: str, message_limit: int = 200, message_offset: int = 0
    ) -> ConversationDetail:
        record = self._get_or_404(conversation_id)
        messages = self._repo.list_messages(
            conversation_id, limit=message_limit, offset=message_offset
        )
        base = self._conversation_out(record, self._repo.count_messages(conversation_id))
        return ConversationDetail(
            **base.model_dump(),
            messages=[self._message_out(message) for message in messages],
            total_messages=self._repo.count_messages(conversation_id),
        )

    def update_conversation(
        self, conversation_id: str, payload: ConversationUpdate
    ) -> ConversationOut:
        self._get_or_404(conversation_id)
        updates: dict[str, Any] = {}
        if payload.title is not None:
            updates["title"] = payload.title.strip()
        if "dataset_id" in payload.model_fields_set:
            if payload.dataset_id is not None:
                self._datasets.get_dataset(payload.dataset_id)
            updates["dataset_id"] = payload.dataset_id
        record = self._repo.update_conversation(conversation_id, **updates)
        assert record is not None
        return self._conversation_out(record, self._repo.count_messages(conversation_id))

    def delete_conversation(self, conversation_id: str) -> None:
        self._get_or_404(conversation_id)
        self._repo.delete_conversation(conversation_id)

    # --------------------------------------------------------------------- chat
    def _tool_context(self, conversation: ConversationRecord) -> ToolContext:
        return ToolContext(
            dataset_service=self._datasets,
            profiling_service=self._profiling,
            cleaning_service=self._cleaning,
            ml_service=self._ml,
            dataset_id=conversation.dataset_id,
            confirmed=False,
        )

    def _history(self, conversation_id: str) -> list[LLMMessage]:
        records = self._repo.list_messages(
            conversation_id, limit=self._settings.assistant_history_limit, ascending=False
        )
        return history_messages(list(reversed(records)))

    def _orchestrator(self) -> Orchestrator:
        provider = self._build_provider(self._provider_config())
        return Orchestrator(
            provider,
            self._registry,
            self._context,
            max_tool_steps=self._settings.assistant_max_tool_steps,
        )

    def _persist_user(self, conversation_id: str, content: str) -> MessageRecord:
        return self._repo.add_message(
            MessageRecord(
                id=str(uuid.uuid4()), conversation_id=conversation_id, role="user", content=content
            )
        )

    def _persist_tool(self, conversation_id: str, execution: ToolExecution) -> MessageRecord:
        payload = execution.result if execution.ok else {"error": execution.error}
        return self._repo.add_message(
            MessageRecord(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="tool",
                content=json.dumps(payload, ensure_ascii=False, default=str)[:20000],
                tool_name=execution.tool,
                tool_arguments=execution.arguments,
                tool_result=payload,
            )
        )

    def _persist_assistant(self, conversation_id: str, turn: AssistantTurn) -> MessageRecord:
        return self._repo.add_message(
            MessageRecord(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="assistant",
                content=turn.text[:20000],
                provider=turn.provider or None,
                model=turn.model,
            )
        )

    def _persist_error(self, conversation_id: str, message: str) -> MessageRecord:
        return self._repo.add_message(
            MessageRecord(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="error",
                content=message[:2000],
            )
        )

    def send_message(self, conversation_id: str, content: str) -> AssistantReply:
        conversation = self._get_or_404(conversation_id)
        try:
            cleaned = clean_message(content)
        except ValueError as exc:
            raise ApiError(422, "invalid_message", str(exc)) from exc
        history = self._history(conversation_id)
        self._persist_user(conversation_id, cleaned)
        try:
            orchestrator = self._orchestrator()
            turn = orchestrator.respond(
                question=cleaned,
                history=history,
                tool_context=self._tool_context(conversation),
            )
        except LLMError as exc:
            self._persist_error(conversation_id, exc.message)
            raise _api_error(exc) from exc
        tool_records = [self._persist_tool(conversation_id, execution) for execution in turn.executions]
        assistant_record = self._persist_assistant(conversation_id, turn)
        return AssistantReply(
            message=self._message_out(assistant_record),
            tool_messages=[self._message_out(record) for record in tool_records],
            provider=turn.provider,
            model=turn.model,
            steps=turn.steps,
        )

    def stream_message(self, conversation_id: str, content: str) -> Iterator[str]:
        """SSE generator: tokens, tool activity and the persisted messages."""
        conversation = self._get_or_404(conversation_id)
        try:
            cleaned = clean_message(content)
        except ValueError as exc:
            raise ApiError(422, "invalid_message", str(exc)) from exc
        history = self._history(conversation_id)
        self._persist_user(conversation_id, cleaned)

        saved = False
        try:
            orchestrator = self._orchestrator()
        except LLMError as exc:
            self._persist_error(conversation_id, exc.message)
            yield sse_event("error", {"code": exc.code, "message": exc.message})
            return

        yield sse_event(
            "meta",
            {
                "conversation_id": conversation_id,
                "provider": orchestrator.provider_name,
                "model": orchestrator.model_name,
            },
        )
        try:
            for event in orchestrator.stream(
                question=cleaned,
                history=history,
                tool_context=self._tool_context(conversation),
            ):
                if event.kind == "token":
                    yield sse_event("token", {"text": event.text})
                elif event.kind == "reset":
                    yield sse_event("reset", {})
                elif event.kind == "tool_start":
                    yield sse_event(
                        "tool_start", {"tool": event.tool, "label": event.label}
                    )
                elif event.kind == "tool_result" and event.execution is not None:
                    record = self._persist_tool(conversation_id, event.execution)
                    yield sse_event(
                        "tool_result",
                        {
                            "tool": event.execution.tool,
                            "ok": event.execution.ok,
                            "error": event.execution.error,
                            "message_id": record.id,
                            "duration_ms": event.execution.duration_ms,
                        },
                    )
                elif event.kind == "done" and event.turn is not None:
                    record = self._persist_assistant(conversation_id, event.turn)
                    saved = True
                    yield sse_event(
                        "done",
                        {
                            "message": self._message_out(record).model_dump(mode="json"),
                            "provider": event.turn.provider,
                            "model": event.turn.model,
                            "steps": event.turn.steps,
                            "error": event.turn.error,
                        },
                    )
        except GeneratorExit:
            if not saved:
                self._persist_error(conversation_id, "The response was interrupted.")
            raise
        except LLMError as exc:
            self._persist_error(conversation_id, exc.message)
            yield sse_event("error", {"code": exc.code, "message": exc.message})
        except Exception:
            logger.exception("Assistant stream failed")
            self._persist_error(conversation_id, "The assistant failed unexpectedly.")
            yield sse_event(
                "error",
                {"code": "assistant_failed", "message": "The assistant failed unexpectedly."},
            )
