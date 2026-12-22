"""Chatting about one request: streaming answers, saved history, fallbacks and errors.

The embedder and the chat models are fakes, so these tests need no model download and never
call Gemini.
"""

import hashlib
import json
from collections.abc import AsyncIterator, Iterator, Sequence
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelAuthenticationError, ModelRateLimitError
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGenerationChunk
from pydantic import Field

from app.api.deps import get_chat_models, get_embedder
from app.clients.gemini import ChatModels
from app.rag.embeddings import EMBEDDING_DIMENSIONS
from tests.api.test_collection_explorer import import_fixture
from tests.api.test_request_versions_and_archive import request_url, requests_by_name


class FakeEmbedder:
    """Deterministic vectors, with a record of every batch it was asked to embed."""

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        return [_vector(text) for text in texts]


def _vector(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    return [digest[i % len(digest)] / 255 for i in range(EMBEDDING_DIMENSIONS)]


class RecordingChatModel(GenericFakeChatModel):
    """Answers with the next message and remembers the prompts it received."""

    prompts: list[list[BaseMessage]] = Field(default_factory=list)

    def _stream(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> Iterator[Any]:
        self.prompts.append(messages)
        return super()._stream(messages, *args, **kwargs)


class FailingChatModel(GenericFakeChatModel):
    """Raises the given error as soon as it is asked anything."""

    error: Exception

    def _stream(self, *args: Any, **kwargs: Any) -> Iterator[ChatGenerationChunk]:
        raise self.error

    async def _astream(self, *args: Any, **kwargs: Any) -> AsyncIterator[ChatGenerationChunk]:
        raise self.error
        yield  # Makes this an async generator, as the base class expects.


def answering(text: str) -> RecordingChatModel:
    return RecordingChatModel(messages=iter([AIMessage(text)]))


def failing(error: Exception) -> FailingChatModel:
    return FailingChatModel(messages=iter([]), error=error)


@pytest.fixture
def embedder(app: FastAPI) -> FakeEmbedder:
    fake = FakeEmbedder()
    app.dependency_overrides[get_embedder] = lambda: fake
    return fake


def use_models(app: FastAPI, primary: Any, fallback: Any = None) -> None:
    models = ChatModels(
        primary=primary,
        primary_name="fake-primary",
        fallback=fallback,
        fallback_name="fake-fallback" if fallback else None,
    )
    app.dependency_overrides[get_chat_models] = lambda: models


def chat_url(client: TestClient) -> str:
    imported = import_fixture(client, "versioned_v2_1")
    orders = requests_by_name(client, imported["id"])["List orders"]
    return f"{request_url(imported['id'], orders['id'])}/chat"


def ask(client: TestClient, url: str, message: str) -> list[tuple[str, dict[str, Any]]]:
    response = client.post(url, json={"message": message})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return parse_events(response.text)


def parse_events(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_a_new_request_has_no_conversation(client: TestClient, embedder: FakeEmbedder) -> None:
    url = chat_url(client)

    assert client.get(url).json() == {"messages": []}


def test_the_answer_streams_and_both_messages_are_saved(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    use_models(app, answering("Send a GET request to the orders endpoint."))
    url = chat_url(client)

    events = ask(client, url, "  How do I list orders?  ")

    kinds = [kind for kind, _ in events]
    assert kinds[-1] == "done"
    assert set(kinds[:-1]) == {"token"}
    streamed = "".join(data["text"] for kind, data in events if kind == "token")
    assert streamed == "Send a GET request to the orders endpoint."
    done = events[-1][1]
    assert done["question"]["content"] == "How do I list orders?"
    assert done["answer"] == {**done["answer"], "content": streamed, "model": "fake-primary"}
    history = client.get(url).json()["messages"]
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "How do I list orders?"),
        ("assistant", streamed),
    ]


def test_the_model_sees_this_request_its_folder_and_the_redacted_question(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    model = answering("Use your own token.")
    use_models(app, model)
    url = chat_url(client)

    ask(client, url, "Is my token Bearer abcdefghijklmnop right?")

    [prompt] = model.prompts
    context = prompt[0].text
    assert "API: List orders" in context
    assert "Folder: Accounts v1" in context
    assert "Collection: Rates API" in context
    assert "Get exchange rates V3" not in context  # other requests are left out
    assert "abcdefghijklmnop" not in prompt[-1].text


def test_earlier_turns_are_sent_as_history(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    url = chat_url(client)
    use_models(app, answering("First answer."))
    ask(client, url, "First question?")
    second = answering("Second answer.")
    use_models(app, second)

    ask(client, url, "Second question?")

    [prompt] = second.prompts
    assert [message.text for message in prompt[1:]] == [
        "First question?",
        "First answer.",
        "Second question?",
    ]


def test_documents_are_embedded_again_only_when_the_request_changes(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    url = chat_url(client)
    use_models(app, answering("One."))
    ask(client, url, "First?")
    first_batches = len(embedder.batches)
    use_models(app, answering("Two."))

    ask(client, url, "Second?")

    # Only the question was embedded the second time.
    assert embedder.batches[first_batches:] == [["Second?"]]
    use_models(app, answering("Three."))
    client.put(url.removesuffix("/chat") + "/version", json={"version": "v9"})

    ask(client, url, "Third?")

    reindexed = embedder.batches[first_batches + 1 :]
    assert len(reindexed) == 2
    assert any("Version: v9" in text for text in reindexed[0])


def test_a_rate_limited_model_falls_back_to_the_second_model(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    use_models(app, failing(ModelRateLimitError("quota")), answering("From the fallback."))
    url = chat_url(client)

    events = ask(client, url, "Hello?")

    assert events[-1][0] == "done"
    assert events[-1][1]["answer"]["model"] == "fake-fallback"


def test_a_rate_limit_with_no_fallback_is_reported_and_nothing_is_saved(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    use_models(app, failing(ModelRateLimitError("quota")))
    url = chat_url(client)

    events = ask(client, url, "Hello?")

    [(kind, data)] = events
    assert kind == "error"
    assert data["error"]["code"] == "rate_limited"
    assert client.get(url).json() == {"messages": []}


def test_errors_that_another_model_cannot_fix_do_not_fall_back(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    fallback = answering("Never used.")
    use_models(app, failing(ModelAuthenticationError("bad key")), fallback)
    url = chat_url(client)

    [(kind, data)] = ask(client, url, "Hello?")

    assert kind == "error"
    assert data["error"]["code"] == "model_error"
    assert fallback.prompts == []


def test_chat_without_a_gemini_key_is_refused(client: TestClient, embedder: FakeEmbedder) -> None:
    url = chat_url(client)

    response = client.post(url, json={"message": "Hello?"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "chat_not_configured"


def test_an_unknown_request_is_not_found(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    use_models(app, answering("Never used."))
    url = chat_url(client)
    parts = url.split("/")
    parts[-2] = "00000000-0000-0000-0000-000000000000"  # the request ID
    unknown = "/".join(parts)

    assert client.post(unknown, json={"message": "Hello?"}).status_code == 404
    assert client.get(unknown).status_code == 404


def test_an_empty_question_is_rejected(client: TestClient, embedder: FakeEmbedder) -> None:
    url = chat_url(client)

    response = client.post(url, json={"message": "   "})

    assert response.status_code == 422


def test_clearing_deletes_the_conversation(
    client: TestClient, app: FastAPI, embedder: FakeEmbedder
) -> None:
    use_models(app, answering("Answer."))
    url = chat_url(client)
    ask(client, url, "Question?")

    assert client.delete(url).status_code == 204
    assert client.get(url).json() == {"messages": []}
