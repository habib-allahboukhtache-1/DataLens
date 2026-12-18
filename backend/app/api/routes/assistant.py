"""AI Assistant routes: providers, settings, conversations and chat (incl. SSE)."""

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import get_assistant_service
from app.engines.assistant.llm.schemas import ProviderInfo
from app.schemas.assistant import (
    AssistantReply,
    AssistantSettingsOut,
    AssistantSettingsUpdate,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    ProviderTestRequest,
    ProviderTestResult,
)
from app.services.assistant_service import AssistantService

router = APIRouter(tags=["assistant"])


@router.get(
    "/assistant/providers",
    response_model=list[ProviderInfo],
    summary="List supported LLM providers",
)
def list_providers(
    service: AssistantService = Depends(get_assistant_service),
) -> list[ProviderInfo]:
    return service.list_providers()


@router.get(
    "/assistant/settings",
    response_model=AssistantSettingsOut,
    summary="Get assistant provider settings (never the API key)",
)
def get_assistant_settings(
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantSettingsOut:
    return service.get_settings()


@router.put(
    "/assistant/settings",
    response_model=AssistantSettingsOut,
    summary="Update assistant provider settings",
    description=(
        "Stores provider/model/base URL/sampling options. An api_key in the body is "
        "write-only: it is stored server-side and never returned (empty string clears it)."
    ),
)
def update_assistant_settings(
    payload: AssistantSettingsUpdate,
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantSettingsOut:
    return service.update_settings(payload)


@router.post(
    "/assistant/providers/test",
    response_model=ProviderTestResult,
    summary="Test a provider connection",
)
def test_provider(
    payload: ProviderTestRequest,
    service: AssistantService = Depends(get_assistant_service),
) -> ProviderTestResult:
    return service.test_provider(payload)


@router.get(
    "/assistant/tools",
    summary="List the tools the assistant may call",
)
def list_tools(service: AssistantService = Depends(get_assistant_service)) -> list[dict]:
    return service.list_tools()


# ------------------------------------------------------------------ conversations
@router.post(
    "/assistant/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conversation",
)
def create_conversation(
    payload: ConversationCreate,
    service: AssistantService = Depends(get_assistant_service),
) -> ConversationOut:
    return service.create_conversation(payload)


@router.get(
    "/assistant/conversations",
    response_model=list[ConversationOut],
    summary="List conversations (newest activity first)",
)
def list_conversations(
    dataset_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: AssistantService = Depends(get_assistant_service),
) -> list[ConversationOut]:
    return service.list_conversations(dataset_id=dataset_id, limit=limit, offset=offset)


@router.get(
    "/assistant/conversations/{conversation_id}",
    response_model=ConversationDetail,
    summary="Get a conversation with paginated message history",
)
def get_conversation(
    conversation_id: str,
    message_limit: int = Query(default=200, ge=1, le=500),
    message_offset: int = Query(default=0, ge=0),
    service: AssistantService = Depends(get_assistant_service),
) -> ConversationDetail:
    return service.get_conversation(
        conversation_id, message_limit=message_limit, message_offset=message_offset
    )


@router.patch(
    "/assistant/conversations/{conversation_id}",
    response_model=ConversationOut,
    summary="Rename a conversation or change its dataset context",
    description="dataset_id: null clears the dataset context.",
)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    service: AssistantService = Depends(get_assistant_service),
) -> ConversationOut:
    return service.update_conversation(conversation_id, payload)


@router.delete(
    "/assistant/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation and its messages",
)
def delete_conversation(
    conversation_id: str,
    service: AssistantService = Depends(get_assistant_service),
) -> Response:
    service.delete_conversation(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------- chat
@router.post(
    "/assistant/conversations/{conversation_id}/messages",
    response_model=AssistantReply,
    summary="Send a message and get the complete assistant reply",
)
def send_message(
    conversation_id: str,
    payload: MessageCreate,
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantReply:
    return service.send_message(conversation_id, payload.content)


@router.post(
    "/assistant/conversations/{conversation_id}/messages/stream",
    summary="Send a message and stream the reply as server-sent events",
    description=(
        "Events: meta, token, reset (retract streamed tool-call text), tool_start, "
        "tool_result, done, error."
    ),
)
def stream_message(
    conversation_id: str,
    payload: MessageCreate,
    service: AssistantService = Depends(get_assistant_service),
) -> StreamingResponse:
    return StreamingResponse(
        service.stream_message(conversation_id, payload.content),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
