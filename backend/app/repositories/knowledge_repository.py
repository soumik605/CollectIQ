import uuid
from collections.abc import Sequence

from sqlalchemy import delete, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_document import KnowledgeDocument
from app.rag.documents import DocumentKind


class KnowledgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_collection(self, collection_id: uuid.UUID) -> None:
        """Until the transaction ends, other indexing of this collection waits.

        Two chats about the same request could otherwise both rebuild its documents.
        """
        await self._session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(collection_id), 0)))
        )

    async def source_hashes(
        self, collection_id: uuid.UUID, item_ids: Sequence[uuid.UUID | None]
    ) -> dict[uuid.UUID | None, str]:
        """The source hash each item's documents were built from; missing items have none.

        A None item ID stands for the collection's own documents.
        """
        ids = [item_id for item_id in item_ids if item_id is not None]
        scope = or_(
            KnowledgeDocument.item_id.in_(ids),
            KnowledgeDocument.item_id.is_(None) if None in item_ids else false(),
        )
        result = await self._session.execute(
            select(KnowledgeDocument.item_id, KnowledgeDocument.source_hash)
            .where(KnowledgeDocument.collection_id == collection_id, scope)
            .distinct()
        )
        return dict(result.all())

    async def replace_documents(
        self,
        collection_id: uuid.UUID,
        item_id: uuid.UUID | None,
        documents: Sequence[KnowledgeDocument],
    ) -> None:
        """Delete the item's documents and add the new ones, so nothing stale remains."""
        await self._session.execute(
            delete(KnowledgeDocument).where(
                KnowledgeDocument.collection_id == collection_id,
                KnowledgeDocument.item_id.is_not_distinct_from(item_id),
            )
        )
        self._session.add_all(documents)
        await self._session.flush()

    async def context_documents(
        self, collection_id: uuid.UUID, item_ids: Sequence[uuid.UUID]
    ) -> list[KnowledgeDocument]:
        """The documents of these items and of the collection, except request details."""
        result = await self._session.scalars(
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.collection_id == collection_id,
                KnowledgeDocument.item_id.in_(item_ids) | KnowledgeDocument.item_id.is_(None),
                KnowledgeDocument.kind != DocumentKind.API_DETAIL,
            )
            .order_by(KnowledgeDocument.position)
        )
        return list(result)

    async def closest_details(
        self,
        collection_id: uuid.UUID,
        item_id: uuid.UUID,
        query_embedding: Sequence[float],
        limit: int,
    ) -> list[KnowledgeDocument]:
        """The request's detail documents most similar to the question, closest first."""
        result = await self._session.scalars(
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.collection_id == collection_id,
                KnowledgeDocument.item_id == item_id,
                KnowledgeDocument.kind == DocumentKind.API_DETAIL,
            )
            .order_by(KnowledgeDocument.embedding.cosine_distance(query_embedding))
            .limit(limit)
        )
        return list(result)
