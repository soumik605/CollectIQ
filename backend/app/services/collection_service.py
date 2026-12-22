"""Imported collections: browsing them, and archiving and versioning their requests.

Archiving and versions change only metadata columns; a request's stored JSON stays as it is.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.models.collection import Collection
from app.models.collection_item import CollectionItem
from app.models.user import User
from app.postman.models import ItemKind, RequestView
from app.postman.request_view import describe_request
from app.postman.versions import VersionCandidate, detect_versions, normalize_version
from app.repositories.collection_repository import (
    CollectionRepository,
    CollectionWithCounts,
    DetectedVersionRow,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class RequestDetail:
    collection: Collection
    item: CollectionItem
    folders: list[CollectionItem]  # outermost first
    view: RequestView


@dataclass(frozen=True)
class ArchivedRequest:
    row: RowMapping  # id, name, method, path, version, archived_at
    folders: list[str]  # outermost first


async def list_collections(session: AsyncSession, owner: User) -> list[CollectionWithCounts]:
    return await CollectionRepository(session).list_for_user(owner.id)


async def get_collection(
    session: AsyncSession, owner: User, collection_id: uuid.UUID
) -> CollectionWithCounts:
    found = await CollectionRepository(session).get_for_user(collection_id, owner.id)
    if found is None:
        raise NotFoundError("This collection does not exist.")
    return found


async def list_items(
    session: AsyncSession, owner: User, collection_id: uuid.UUID
) -> Sequence[RowMapping]:
    await get_collection(session, owner, collection_id)  # checks it exists and is the user's
    return await CollectionRepository(session).list_item_summaries(collection_id)


async def get_request(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> RequestDetail:
    """The request, read from its stored JSON along with what it inherits from above."""
    found = await get_collection(session, owner, collection_id)
    repository = CollectionRepository(session)
    item = await repository.get_item(collection_id, request_id)
    if item is None or item.kind != ItemKind.REQUEST:
        raise NotFoundError("This request does not exist in the collection.")
    folders = await repository.folders_above(item)
    view = describe_request(found.collection.raw, [folder.raw for folder in folders], item.raw)
    return RequestDetail(collection=found.collection, item=item, folders=folders, view=view)


async def list_archived(
    session: AsyncSession, owner: User, collection_id: uuid.UUID
) -> list[ArchivedRequest]:
    await get_collection(session, owner, collection_id)
    repository = CollectionRepository(session)
    archived = await repository.list_archived(collection_id)
    if not archived:
        return []
    folders = {folder["id"]: folder for folder in await repository.list_folders(collection_id)}
    return [ArchivedRequest(row, _folder_path(row["parent_id"], folders)) for row in archived]


async def archive_request(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> RequestDetail:
    """Hide a request from browsing and search. Archiving it again changes nothing."""
    found = await get_request(session, owner, collection_id, request_id)
    if found.item.archived_at is None:
        found.item.archived_at = datetime.now(UTC)
        await session.commit()
        logger.info("request_archived", collection_id=collection_id, request_id=request_id)
    return found


async def restore_request(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> RequestDetail:
    found = await get_request(session, owner, collection_id, request_id)
    if found.item.archived_at is not None:
        found.item.archived_at = None
        await session.commit()
        logger.info("request_restored", collection_id=collection_id, request_id=request_id)
    return found


async def assign_version(
    session: AsyncSession,
    owner: User,
    collection_id: uuid.UUID,
    request_id: uuid.UUID,
    version: str | None,
) -> RequestDetail:
    """Correct a request's version; None marks it as unknown. Detection never overrides this."""
    found = await get_request(session, owner, collection_id, request_id)
    found.item.version_assigned = True
    found.item.assigned_version = normalize_version(version) if version else None
    await session.commit()
    logger.info(
        "request_version_assigned",
        collection_id=collection_id,
        request_id=request_id,
        version=found.item.assigned_version,
    )
    return found


async def reset_version(
    session: AsyncSession, owner: User, collection_id: uuid.UUID, request_id: uuid.UUID
) -> RequestDetail:
    """Go back to the detected version."""
    found = await get_request(session, owner, collection_id, request_id)
    found.item.version_assigned = False
    found.item.assigned_version = None
    await session.commit()
    logger.info("request_version_reset", collection_id=collection_id, request_id=request_id)
    return found


async def redetect_versions(session: AsyncSession, collection_id: uuid.UUID) -> int:
    """Detect every request's version again, such as after the rules change.

    Versions users assigned are kept. Returns how many requests have a detected version.
    """
    repository = CollectionRepository(session)
    rows = await repository.list_version_candidates(collection_id)
    index_of = {row["id"]: index for index, row in enumerate(rows)}
    detected = detect_versions(
        [
            VersionCandidate(
                parent=None if row["parent_id"] is None else index_of[row["parent_id"]],
                kind=row["kind"],
                name=row["name"],
                path=row["path"],
            )
            for row in rows
        ]
    )
    await repository.set_detected_versions(
        [
            DetectedVersionRow(
                item_id=row["id"],
                version=version.version if version else None,
                source=version.source if version else None,
                evidence=version.evidence if version else None,
            )
            for row, version in zip(rows, detected, strict=True)
            if row["kind"] == ItemKind.REQUEST
        ]
    )
    await session.commit()
    return sum(version is not None for version in detected)


def _folder_path(parent_id: uuid.UUID | None, folders: Mapping[uuid.UUID, RowMapping]) -> list[str]:
    names: list[str] = []
    while parent_id is not None:
        folder = folders[parent_id]
        names.append(folder["name"])
        parent_id = folder["parent_id"]
    return names[::-1]
