"""Chat about one request: grounded answers from Gemini, kept as a conversation per request.

A turn has two halves. `prepare_turn` runs before the response starts: it checks access, brings
the request's knowledge documents up to date, retrieves those relevant to the question and
builds the prompt; its errors are ordinary JSON errors. `answer` then streams the answer and,
once it is complete, saves the question and the answer together. A failed or interrupted answer
saves nothing, so retrying simply asks again.
"""

import time
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from langchain_core.exceptions import (
    ContextOverflowError,
    ModelAPIError,
    ModelAuthenticationError,
    ModelConnectionError,
    ModelError,
    ModelNotFoundError,
    ModelPermissionDeniedError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.gemini import ChatModels
from app.core.errors import (
    AppError,
    ChatNotConfiguredError,
    ModelFailedError,
    ModelRateLimitedError,
    NotFoundError,
)
from app.core.logging import get_logger
from app.models.conversation import ChatMessage, ChatRole, Conversation
from app.models.user import User
from app.postman.models import ItemKind
from app.rag.embeddings import Embedder
from app.rag.prompts import api_chat_messages
from app.repositories.collection_repository import CollectionRepository
from app.repositories.conversation_repository import ConversationRepository
from app.services import collection_service, knowledge_service

logger = get_logger(__name__)

# Worth trying the fallback model for: the main one is busy, missing or failing, not the request.
_FALLBACK_ERRORS = (
    ModelRateLimitError,
    ModelNotFoundError,
    ModelAPIError,
    ModelTimeoutError,
    ModelConnectionError,
)


@dataclass(frozen=True)
class ChatTurn:
    collection_id: uuid.UUID
    item_id: uuid.UUID
    question: str
    asked_at: datetime
    prompt: list[BaseMessage]


@dataclass(frozen=True)
class AnswerChunk:
    text: str


@dataclass(frozen=True)
class AnswerDone:
    """The answer is complete and saved, together with its question."""

    question: ChatMessage
    answer: ChatMessage


async def get_history(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> list[ChatMessage]:
    await _ensure_request_exists(session, owner, collection_id, request_id)
    repository = ConversationRepository(session)
    conversation = await repository.get_for_item(owner.id, request_id)
    return await repository.messages(conversation.id) if conversation else []


async def clear_history(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> None:
    await _ensure_request_exists(session, owner, collection_id, request_id)
    repository = ConversationRepository(session)
    conversation = await repository.get_for_item(owner.id, request_id)
    if conversation:
        await repository.delete(conversation.id)
        await session.commit()
        logger.info("api_chat_cleared", item_id=request_id)


async def prepare_turn(
    session: AsyncSession,
    owner: User,
    embedder: Embedder,
    chat_models: ChatModels | None,
    history_limit: int,
    collection_id: uuid.UUID,
    request_id: uuid.UUID,
    question: str,
) -> ChatTurn:
    if chat_models is None:
        raise ChatNotConfiguredError(
            "AI chat is not set up. Add GEMINI_API_KEY to .env and restart the backend."
        )
    asked_at = datetime.now(UTC)
    detail = await collection_service.get_request(session, owner, collection_id, request_id)
    await knowledge_service.ensure_request_indexed(
        session, embedder, detail.collection, detail.item, detail.folders, detail.view
    )
    await session.commit()

    documents = await knowledge_service.retrieve_request_context(
        session, embedder, collection_id, detail.item, detail.folders, question
    )
    repository = ConversationRepository(session)
    conversation = await repository.get_for_item(owner.id, request_id)
    history = (
        await repository.recent_messages(conversation.id, history_limit) if conversation else []
    )
    view = detail.view
    label = f'"{view.name}" ({view.method} {view.url.path if view.url else "no URL"})'
    return ChatTurn(
        collection_id=collection_id,
        item_id=request_id,
        question=question,
        asked_at=asked_at,
        prompt=api_chat_messages(label, documents, history, question),
    )


async def answer(
    turn: ChatTurn,
    chat_models: ChatModels,
    session_factory: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
) -> AsyncIterator[AnswerChunk | AnswerDone]:
    """Stream the answer, then save the turn. Raises an AppError if no answer could be made.

    It saves with its own session: it runs while the response streams, after the request's
    session may already be closed.
    """
    started = time.perf_counter()
    parts: list[str] = []
    model_name = ""
    async for name, text in _stream(chat_models, turn.prompt):
        model_name = name
        parts.append(text)
        yield AnswerChunk(text)

    content = "".join(parts).strip()
    if not content:
        raise ModelFailedError("Gemini returned an empty answer. Try again.")

    async with session_factory() as session:
        question, saved = await _save_turn(session, owner_id, turn, content, model_name)
    logger.info(
        "api_chat_answered",
        item_id=turn.item_id,
        model=model_name,
        answer_chars=len(content),
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    yield AnswerDone(question=question, answer=saved)


async def _stream(
    chat_models: ChatModels, prompt: Sequence[BaseMessage]
) -> AsyncIterator[tuple[str, str]]:
    """Text pieces with the model that wrote them. Falls back only before any text was sent."""
    candidates: list[tuple[BaseChatModel, str]] = [(chat_models.primary, chat_models.primary_name)]
    if chat_models.fallback is not None and chat_models.fallback_name:
        candidates.append((chat_models.fallback, chat_models.fallback_name))

    for attempt, (model, name) in enumerate(candidates):
        sent_any = False
        try:
            async for chunk in model.astream(list(prompt)):
                if chunk.text:
                    sent_any = True
                    yield name, chunk.text
            return
        except ModelError as exc:
            is_last = attempt == len(candidates) - 1
            if sent_any or is_last or not isinstance(exc, _FALLBACK_ERRORS):
                raise _as_app_error(exc, name) from exc
            logger.warning("chat_model_fallback", model=name, reason=type(exc).__name__)


def _as_app_error(exc: ModelError, model_name: str) -> AppError:
    logger.warning("chat_model_failed", model=model_name, reason=type(exc).__name__)
    if isinstance(exc, ModelRateLimitError):
        return ModelRateLimitedError(
            "Gemini's rate limit was reached, even after retrying. Wait a minute, then try again."
        )
    if isinstance(exc, ModelAuthenticationError | ModelPermissionDeniedError):
        return ModelFailedError("Gemini rejected the API key. Check GEMINI_API_KEY in .env.")
    if isinstance(exc, ModelNotFoundError):
        return ModelFailedError(
            f"The Gemini model {model_name} is not available. Check GEMINI_MODEL in .env."
        )
    if isinstance(exc, ModelTimeoutError):
        return ModelFailedError("Gemini took too long to answer. Try again.")
    if isinstance(exc, ModelRefusalError):
        return ModelFailedError("Gemini declined to answer this question. Try rephrasing it.")
    if isinstance(exc, ContextOverflowError):
        return ModelFailedError(
            "The conversation is too long for the model. Clear it and ask again."
        )
    return ModelFailedError("Gemini could not answer right now. Try again in a moment.")


async def _save_turn(
    session: AsyncSession, owner_id: uuid.UUID, turn: ChatTurn, content: str, model: str
) -> tuple[ChatMessage, ChatMessage]:
    repository = ConversationRepository(session)
    conversation = await _conversation(session, repository, owner_id, turn)
    answered_at = datetime.now(UTC)
    # Explicit times: in one transaction, the database's now() would give both the same time.
    question = ChatMessage(
        conversation_id=conversation.id,
        role=ChatRole.USER,
        content=turn.question,
        created_at=turn.asked_at,
    )
    answer_message = ChatMessage(
        conversation_id=conversation.id,
        role=ChatRole.ASSISTANT,
        content=content,
        model=model,
        created_at=answered_at,
    )
    await repository.add_messages([question, answer_message])
    conversation.updated_at = answered_at
    await session.commit()
    return question, answer_message


async def _conversation(
    session: AsyncSession, repository: ConversationRepository, owner_id: uuid.UUID, turn: ChatTurn
) -> Conversation:
    existing = await repository.get_for_item(owner_id, turn.item_id)
    if existing:
        return existing
    try:
        async with session.begin_nested():
            return await repository.add(
                Conversation(
                    user_id=owner_id, collection_id=turn.collection_id, item_id=turn.item_id
                )
            )
    except IntegrityError:
        # Another answer created it at the same moment.
        created = await repository.get_for_item(owner_id, turn.item_id)
        if created is None:
            raise
        return created


async def _ensure_request_exists(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> None:
    await collection_service.get_collection(session, owner, collection_id)
    item = await CollectionRepository(session).get_item(collection_id, request_id)
    if item is None or item.kind != ItemKind.REQUEST:
        raise NotFoundError("This request does not exist in the collection.")
