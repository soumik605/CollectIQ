"""Indexing and retrieval of knowledge documents for one request.

Documents are built on demand: before a question about a request is answered, the documents of
that request, its folders and its collection are checked against a fingerprint of their source
JSON and rebuilt only if it changed. Editing one request therefore re-indexes only that request.
"""

import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.collection import Collection
from app.models.collection_item import CollectionItem
from app.models.knowledge_document import KnowledgeDocument
from app.postman.models import RequestView
from app.rag.documents import (
    PreparedDocument,
    RequestVersionInfo,
    api_documents,
    collection_documents,
    folder_documents,
    source_hash,
)
from app.rag.embeddings import Embedder
from app.repositories.knowledge_repository import KnowledgeRepository

# How many detail documents (examples, scripts, long descriptions) go with each question.
MAX_DETAIL_DOCUMENTS = 4

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class _Source:
    """What one item's documents are built from."""

    item_id: uuid.UUID | None  # None: the collection itself
    fingerprint: str
    # Called only when the fingerprint changed, so unchanged sources cost nothing.
    build: Callable[[], list[PreparedDocument]]


async def ensure_request_indexed(
    session: AsyncSession,
    embedder: Embedder,
    collection: Collection,
    item: CollectionItem,
    folders: Sequence[CollectionItem],
    view: RequestView,
) -> int:
    """Rebuild whatever documents of the request and its parents are out of date.

    Returns how many documents were rebuilt. The caller commits.
    """
    repository = KnowledgeRepository(session)
    await repository.lock_collection(collection.id)

    sources = _sources(collection, item, folders, view)
    stored = await repository.source_hashes(collection.id, [source.item_id for source in sources])
    stale = [source for source in sources if stored.get(source.item_id) != source.fingerprint]
    if not stale:
        return 0

    started = time.perf_counter()
    prepared = [(source, source.build()) for source in stale]
    texts = [document.content for _, documents in prepared for document in documents]
    vectors = iter(await embedder.embed(texts))
    for source, documents in prepared:
        rows = [
            KnowledgeDocument(
                collection_id=collection.id,
                item_id=source.item_id,
                kind=document.kind,
                position=position,
                title=document.title,
                content=document.content,
                source_hash=source.fingerprint,
                embedding=next(vectors),
            )
            for position, document in enumerate(documents)
        ]
        await repository.replace_documents(collection.id, source.item_id, rows)

    logger.info(
        "knowledge_indexed",
        collection_id=collection.id,
        item_id=item.id,
        sources=len(stale),
        documents=len(texts),
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return len(texts)


async def retrieve_request_context(
    session: AsyncSession,
    embedder: Embedder,
    collection_id: uuid.UUID,
    item: CollectionItem,
    folders: Sequence[CollectionItem],
    question: str,
) -> list[KnowledgeDocument]:
    """The documents for a question about one request, and only that request, most useful first.

    The request's main document comes first, then those of its folders (nearest first) and of
    the collection, then its detail documents closest in meaning to the question, then any
    continued folder or collection descriptions. The prompt cuts from the end if it is too long.
    """
    repository = KnowledgeRepository(session)
    context = await repository.context_documents(
        collection_id, [*(folder.id for folder in folders), item.id]
    )
    [query_embedding] = await embedder.embed([question])
    details = await repository.closest_details(
        collection_id, item.id, query_embedding, MAX_DETAIL_DOCUMENTS
    )

    # Lower comes first: the request, then folders from the nearest out, then the collection.
    nearness = {item.id: 0, None: len(folders) + 1}
    nearness.update({folder.id: len(folders) - depth for depth, folder in enumerate(folders)})
    main = sorted(
        (document for document in context if document.position == 0),
        key=lambda document: nearness[document.item_id],
    )
    continued = [document for document in context if document.position > 0]
    return main + details + continued


def _sources(
    collection: Collection,
    item: CollectionItem,
    folders: Sequence[CollectionItem],
    view: RequestView,
) -> list[_Source]:
    folder_names = [folder.name for folder in folders]
    version = RequestVersionInfo(
        value=item.version, assigned=item.version_assigned, source=item.version_source
    )
    sources = [
        _Source(
            None,
            source_hash(collection.raw),
            partial(collection_documents, collection.raw),
        )
    ]
    for depth, folder in enumerate(folders):
        path = folder_names[: depth + 1]
        sources.append(
            _Source(
                folder.id,
                source_hash(folder.raw, path),
                partial(folder_documents, folder.raw, path),
            )
        )
    # The request's documents also describe what it inherits, so they depend on its parents.
    sources.append(
        _Source(
            item.id,
            source_hash(
                item.raw,
                [folder.raw for folder in folders],
                collection.raw,
                folder_names,
                version.value,
                version.assigned,
                version.source,
            ),
            partial(api_documents, view, folder_names, version),
        )
    )
    return sources
