"""Assistant HTTP API with scripted providers (no network, no paid APIs)."""

import json

from app.engines.assistant.llm.provider import PROVIDER_AUTH, LLMError
from tests.assistant_helpers import (
    FailingProvider,
    FakeProvider,
    install_fake_provider,
    sse_frames,
    tool_call,
)
from tests.ml_helpers import make_classification_frame, upload_frame


def create_conversation(client, dataset_id: str | None = None, title: str = "Chat") -> str:
    payload = {"title": title}
    if dataset_id is not None:
        payload["dataset_id"] = dataset_id
    response = client.post("/api/v1/assistant/conversations", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_providers_and_settings_never_expose_secrets(client):
    providers = client.get("/api/v1/assistant/providers")
    assert providers.status_code == 200
    assert {item["name"] for item in providers.json()} == {
        "openai_compatible",
        "ollama",
        "gemini",
    }

    initial = client.get("/api/v1/assistant/settings").json()
    assert initial["api_key_configured"] is False
    assert initial["provider"] == "ollama"

    updated = client.put(
        "/api/v1/assistant/settings",
        json={
            "provider": "openai_compatible",
            "model": "gpt-test",
            "base_url": "https://example.test/v1",
            "api_key": "sk-secret-1",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["api_key_configured"] is True
    assert "sk-secret-1" not in updated.text
    assert "sk-secret-1" not in client.get("/api/v1/assistant/settings").text

    cleared = client.put("/api/v1/assistant/settings", json={"api_key": ""})
    assert cleared.json()["api_key_configured"] is False

    invalid = client.put("/api/v1/assistant/settings", json={"provider": "nope"})
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "invalid_provider"


def test_settings_base_url_can_be_cleared_with_null(client):
    client.put(
        "/api/v1/assistant/settings",
        json={"base_url": "http://127.0.0.1:11500/v1", "model": "m"},
    )
    assert client.get("/api/v1/assistant/settings").json()["base_url"] == (
        "http://127.0.0.1:11500/v1"
    )
    cleared = client.put("/api/v1/assistant/settings", json={"base_url": None})
    assert cleared.json()["base_url"] is None


def test_provider_connection_test_reports_success_and_failure(client):
    install_fake_provider(client, FakeProvider(["ok"]))
    success = client.post(
        "/api/v1/assistant/providers/test", json={"provider": "ollama", "model": "fake"}
    ).json()
    assert success["ok"] is True
    assert success["reply"] == "ok"
    assert success["latency_ms"] >= 0

    install_fake_provider(client, FailingProvider(LLMError("bad key", code=PROVIDER_AUTH)))
    failure = client.post(
        "/api/v1/assistant/providers/test", json={"provider": "ollama", "model": "fake"}
    ).json()
    assert failure["ok"] is False
    assert failure["error_code"] == PROVIDER_AUTH


def test_tools_endpoint_lists_read_only_tools(client):
    tools = client.get("/api/v1/assistant/tools").json()
    assert len(tools) == 15
    assert all(tool["permission"] == "read" for tool in tools)


def test_conversation_crud_and_dataset_context(client):
    dataset = upload_frame(client, make_classification_frame())
    conversation_id = create_conversation(client, dataset["id"], title="First")

    listed = client.get("/api/v1/assistant/conversations").json()
    assert listed[0]["id"] == conversation_id
    assert listed[0]["dataset_id"] == dataset["id"]
    assert listed[0]["message_count"] == 0

    renamed = client.patch(
        f"/api/v1/assistant/conversations/{conversation_id}", json={"title": "Renamed"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed"

    cleared = client.patch(
        f"/api/v1/assistant/conversations/{conversation_id}", json={"dataset_id": None}
    )
    assert cleared.json()["dataset_id"] is None

    unknown_dataset = client.post(
        "/api/v1/assistant/conversations", json={"dataset_id": "does-not-exist"}
    )
    assert unknown_dataset.status_code == 404

    missing = client.get("/api/v1/assistant/conversations/nope")
    assert missing.status_code == 404
    assert missing.json()["code"] == "conversation_not_found"

    deleted = client.delete(f"/api/v1/assistant/conversations/{conversation_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/assistant/conversations/{conversation_id}").status_code == 404


def test_plain_answer_roundtrip(client):
    install_fake_provider(client, FakeProvider(["Hello from the fake."]))
    conversation_id = create_conversation(client)
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "hi"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message"]["role"] == "assistant"
    assert body["message"]["content"] == "Hello from the fake."
    assert body["provider"] == "ollama"
    assert body["model"] == "fake-model"
    assert body["tool_messages"] == []

    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]


def test_tool_call_is_persisted_with_real_results(client):
    dataset = upload_frame(client, make_classification_frame())
    install_fake_provider(
        client,
        FakeProvider([tool_call("get_dataset_info", {}), "The dataset has 90 rows."]),
    )
    conversation_id = create_conversation(client, dataset["id"])
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "how many rows?"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message"]["content"] == "The dataset has 90 rows."
    assert len(body["tool_messages"]) == 1
    tool_message = body["tool_messages"][0]
    assert tool_message["tool_name"] == "get_dataset_info"
    assert tool_message["tool_result"]["rows"] == 90

    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "tool", "assistant"]


def test_dataset_boundary_is_enforced_in_chat(client):
    first = upload_frame(client, make_classification_frame())
    second = upload_frame(client, make_classification_frame(seed=99))
    install_fake_provider(
        client,
        FakeProvider(
            [tool_call("get_dataset_info", {"dataset_id": second["id"]}), "I cannot access it."]
        ),
    )
    conversation_id = create_conversation(client, first["id"])
    body = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "show me the other dataset"},
    ).json()
    tool_message = body["tool_messages"][0]
    assert tool_message["tool_result"]["error"]["code"] == "dataset_out_of_scope"


def test_provider_failure_returns_structured_error_and_is_stored(client):
    install_fake_provider(client, FailingProvider(LLMError("bad key", code=PROVIDER_AUTH)))
    conversation_id = create_conversation(client)
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "hi"},
    )
    assert response.status_code == 502
    assert response.json()["code"] == PROVIDER_AUTH
    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "error"]


def test_unconfigured_provider_returns_400(client):
    conversation_id = create_conversation(client)
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "hi"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "provider_not_configured"


def test_message_validation(client):
    conversation_id = create_conversation(client)
    blank = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages",
        json={"content": "   "},
    )
    assert blank.status_code == 422
    missing_conversation = client.post(
        "/api/v1/assistant/conversations/nope/messages", json={"content": "hi"}
    )
    assert missing_conversation.status_code == 404


def test_streaming_plain_answer(client):
    install_fake_provider(client, FakeProvider(["Streamed reply."]))
    conversation_id = create_conversation(client)
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages/stream",
        json={"content": "hi"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = sse_frames(response.text)
    events = [event for event, _ in frames]
    assert events[0] == "meta"
    assert "token" in events
    assert events[-1] == "done"
    done = json.loads(frames[-1][1])
    assert done["message"]["content"] == "Streamed reply."
    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "assistant"]


def test_streaming_tool_activity(client):
    dataset = upload_frame(client, make_classification_frame())
    install_fake_provider(
        client,
        FakeProvider(
            [
                tool_call("calculate_statistic", {"column": "x1", "statistic": "mean"}),
                "The mean is computed.",
            ]
        ),
    )
    conversation_id = create_conversation(client, dataset["id"])
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages/stream",
        json={"content": "mean of x1?"},
    )
    frames = sse_frames(response.text)
    events = [event for event, _ in frames]
    assert "reset" in events
    assert "tool_start" in events
    assert "tool_result" in events
    assert events[-1] == "done"
    tool_result = json.loads(next(data for event, data in frames if event == "tool_result"))
    assert tool_result["ok"] is True
    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert [message["role"] for message in detail["messages"]] == ["user", "tool", "assistant"]


def test_streaming_failure_emits_error_event(client):
    install_fake_provider(client, FailingProvider(LLMError("upstream down")))
    conversation_id = create_conversation(client)
    response = client.post(
        f"/api/v1/assistant/conversations/{conversation_id}/messages/stream",
        json={"content": "hi"},
    )
    frames = sse_frames(response.text)
    events = [event for event, _ in frames]
    assert events[-1] == "error"
    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert detail["messages"][-1]["role"] == "error"


def test_streaming_interruption_is_recorded(client):
    install_fake_provider(client, FakeProvider(["A long answer. " * 40]))
    conversation_id = create_conversation(client)
    service = client.app.state.assistant_service
    generator = service.stream_message(conversation_id, "hi")
    next(generator)  # meta
    next(generator)  # first token
    generator.close()
    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}").json()
    assert any(
        message["role"] == "error" and "interrupted" in message["content"].lower()
        for message in detail["messages"]
    )


def test_message_history_pagination(client):
    install_fake_provider(client, FakeProvider(["one", "two", "three"]))
    conversation_id = create_conversation(client)
    for question in ("q1", "q2", "q3"):
        client.post(
            f"/api/v1/assistant/conversations/{conversation_id}/messages",
            json={"content": question},
        )
    page = client.get(
        f"/api/v1/assistant/conversations/{conversation_id}",
        params={"message_limit": 2, "message_offset": 0},
    ).json()
    assert page["total_messages"] == 6
    assert len(page["messages"]) == 2
    assert page["messages"][0]["content"] == "q1"
