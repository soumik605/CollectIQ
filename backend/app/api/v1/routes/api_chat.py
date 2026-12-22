"""Chat about one request. Answers stream as Server-Sent Events."""

import json
import uuid
from collections.abc import AsyncIterator
from http import HTTPStatus
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import (
    AppSettings,
    ChatModelsDep,
    CurrentUser,
    DbSession,
    EmbedderDep,
    SessionFactory,
)
from app.clients.gemini import ChatModels
from app.core.errors import AppError, error_body
from app.core.logging import get_logger
from app.models.conversation import ChatMessage
from app.schemas.chat import ChatHistory, ChatMessageRead, ChatQuestion
from app.services import api_chat_service
from app.services.api_chat_service import AnswerChunk, ChatTurn

router = APIRouter(prefix="/collections", tags=["chat"])

logger = get_logger(__name__)


@router.get("/{collection_id}/requests/{request_id}/chat")
async def get_api_chat(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> ChatHistory:
    """The conversation about this request, oldest message first; empty if there is none."""
    messages = await api_chat_service.get_history(session, user, collection_id, request_id)
    return ChatHistory(messages=[ChatMessageRead.model_validate(m) for m in messages])


@router.delete("/{collection_id}/requests/{request_id}/chat", status_code=HTTPStatus.NO_CONTENT)
async def clear_api_chat(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> None:
    """Delete the conversation about this request."""
    await api_chat_service.clear_history(session, user, collection_id, request_id)


@router.post(
    "/{collection_id}/requests/{request_id}/chat",
    response_class=StreamingResponse,
    responses={HTTPStatus.OK: {"content": {"text/event-stream": {}}}},
)
async def ask_api_chat(
    collection_id: uuid.UUID,
    request_id: uuid.UUID,
    body: ChatQuestion,
    session: DbSession,
    session_factory: SessionFactory,
    user: CurrentUser,
    settings: AppSettings,
    embedder: EmbedderDep,
    chat_models: ChatModelsDep,
) -> StreamingResponse:
    """Ask a question about this request. The answer streams as Server-Sent Events:

    - `token`: `{"text": ...}`, the next piece of the answer;
    - `done`: `{"question": ..., "answer": ...}`, both messages as saved;
    - `error`: the usual error JSON. Nothing is saved, so the question can simply be asked again.

    Errors found before the answer starts (unknown request, chat not set up) are plain JSON
    errors with their HTTP status.
    """
    turn = await api_chat_service.prepare_turn(
        session,
        user,
        embedder,
        chat_models,
        settings.chat_history_messages,
        collection_id,
        request_id,
        body.message,
    )
    assert chat_models is not None  # noqa: S101 - prepare_turn refuses to run without models
    return StreamingResponse(
        _events(turn, chat_models, session_factory, user.id),
        media_type="text/event-stream",
        # Proxies must pass each piece on at once instead of buffering the answer.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _events(
    turn: ChatTurn,
    chat_models: ChatModels,
    session_factory: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
) -> AsyncIterator[str]:
    try:
        async for event in api_chat_service.answer(turn, chat_models, session_factory, owner_id):
            if isinstance(event, AnswerChunk):
                yield _sse("token", {"text": event.text})
            else:
                yield _sse(
                    "done",
                    {
                        "question": _message_json(event.question),
                        "answer": _message_json(event.answer),
                    },
                )
    except AppError as exc:
        yield _sse("error", error_body(exc.code, exc.message, exc.details))
    except Exception:
        # The response has started, so the error handlers cannot turn this into a 500.
        logger.exception("api_chat_failed", item_id=turn.item_id)
        yield _sse("error", error_body("internal_error", "An unexpected error occurred."))


def _message_json(message: ChatMessage) -> dict[str, Any]:
    result: dict[str, Any] = ChatMessageRead.model_validate(message).model_dump(mode="json")
    return result


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
