"""Read imported collections: the list, one collection, its tree and its requests."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.collection_item import CollectionItem
from app.models.user import User
from app.postman.models import ItemKind, RequestView
from app.postman.request_view import describe_request
from app.repositories.collection_repository import CollectionRepository, CollectionWithCounts


@dataclass(frozen=True)
class RequestDetail:
    item: CollectionItem
    folders: list[CollectionItem]  # outermost first
    view: RequestView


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
    return RequestDetail(item=item, folders=folders, view=view)
