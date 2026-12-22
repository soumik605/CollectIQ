import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import ChatMessage, Conversation


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_for_item(self, user_id: uuid.UUID, item_id: uuid.UUID) -> Conversation | None:
        return await self._session.scalar(
            select(Conversation).where(
                Conversation.user_id == user_id, Conversation.item_id == item_id
            )
        )

    async def add(self, conversation: Conversation) -> Conversation:
        self._session.add(conversation)
        await self._session.flush()
        return conversation

    async def messages(self, conversation_id: uuid.UUID) -> list[ChatMessage]:
        """Every message, oldest first."""
        result = await self._session.scalars(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.created_at, ChatMessage.id)
        )
        return list(result)

    async def recent_messages(self, conversation_id: uuid.UUID, limit: int) -> list[ChatMessage]:
        """The last `limit` messages, oldest first."""
        if limit <= 0:
            return []
        result = await self._session.scalars(
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )
        return list(reversed(list(result)))

    async def add_messages(self, messages: Sequence[ChatMessage]) -> None:
        self._session.add_all(messages)
        await self._session.flush()

    async def delete(self, conversation_id: uuid.UUID) -> None:
        await self._session.execute(delete(Conversation).where(Conversation.id == conversation_id))
