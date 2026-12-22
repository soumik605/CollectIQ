"""Imported collections are stored as normalized rows, and the original stays untouched."""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import undefer

from app.models.collection import Collection
from app.models.collection_item import CollectionItem
from app.postman.parser import assemble_collection
from app.services.collection_import_service import import_from_text
from app.services.collection_service import redetect_versions
from app.services.user_service import get_default_user
from tests.fixtures import collection_path, load_collection


@pytest.fixture
async def shop_id(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[uuid.UUID]:
    async with session_factory() as session:
        owner = await get_default_user(session)
        text = collection_path("nested_v2_1").read_text(encoding="utf-8")
        imported = await import_from_text(session, owner, text)
        collection_id = imported.collection.id
    yield collection_id
    async with session_factory() as session:
        await session.execute(delete(Collection).where(Collection.id == collection_id))
        await session.commit()


async def load_items(session: AsyncSession, collection_id: uuid.UUID) -> list[CollectionItem]:
    result = await session.scalars(
        select(CollectionItem)
        .where(CollectionItem.collection_id == collection_id)
        .options(undefer(CollectionItem.raw))
    )
    return list(result)


async def load_collection_row(session: AsyncSession, collection_id: uuid.UUID) -> Collection:
    collection = await session.get(
        Collection, collection_id, options=[undefer(Collection.original_json)]
    )
    assert collection is not None
    return collection


async def test_nested_collection_is_stored_with_its_hierarchy(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        items = await load_items(session, shop_id)

    by_id = {item.id: item for item in items}
    paths = {
        item.source_path: (item.kind, by_id[item.parent_id].name if item.parent_id else None)
        for item in items
    }
    assert len(items) == 11
    assert sum(item.kind == "request" for item in items) == 7
    assert paths["item[0].item[1].item[0]"] == ("request", "Archive")
    assert paths["item[0].item[1].item[1]"] == ("folder", "Archive")
    assert paths["item[1]"] == ("request", None)

    restore = next(item for item in items if item.name == "Restore order")
    assert (restore.method, restore.path) == ("POST", "/v2/orders/:orderId/restore")
    assert restore.url == "{{baseUrl}}/v2/orders/:orderId/restore"
    assert restore.position == 0


async def test_stored_rows_rebuild_the_original_collection(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        collection = await load_collection_row(session, shop_id)
        items = await load_items(session, shop_id)

    rebuilt = assemble_collection(collection.raw, items)

    assert rebuilt == load_collection("nested_v2_1")
    assert rebuilt == collection.original_json


async def test_the_original_is_unchanged_after_the_current_collection_is_edited(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        collection = await load_collection_row(session, shop_id)
        collection.name = "Renamed"
        collection.raw = {**collection.raw, "variable": []}
        first = (await load_items(session, shop_id))[0]
        first.raw = {**first.raw, "name": "Renamed folder"}
        await session.commit()

    async with session_factory() as session:
        collection = await load_collection_row(session, shop_id)

    assert collection.name == "Renamed"
    assert collection.original_json == load_collection("nested_v2_1")


async def test_the_database_refuses_to_change_the_original(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        with pytest.raises(DBAPIError, match="cannot change"):
            await session.execute(
                update(Collection).where(Collection.id == shop_id).values(original_json={})
            )


async def test_deleting_a_collection_deletes_its_items(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        await session.execute(delete(Collection).where(Collection.id == shop_id))
        await session.commit()

        assert await load_items(session, shop_id) == []


async def test_detecting_versions_again_keeps_what_users_assigned(
    session_factory: async_sessionmaker[AsyncSession], shop_id: uuid.UUID
) -> None:
    async with session_factory() as session:
        await session.execute(
            update(CollectionItem)
            .where(CollectionItem.collection_id == shop_id)
            .values(detected_version=None, version_source=None, version_evidence=None)
        )
        await session.execute(
            update(CollectionItem)
            .where(CollectionItem.collection_id == shop_id, CollectionItem.name == "Cancel order")
            .values(version_assigned=True, assigned_version="v9")
        )
        await session.commit()

    async with session_factory() as session:
        found = await redetect_versions(session, shop_id)

    async with session_factory() as session:
        versions = {
            item.name: (item.detected_version, item.version)
            for item in await load_items(session, shop_id)
            if item.kind == "request"
        }
    assert found == 5
    assert versions["Restore order"] == ("v2", "v2")
    assert versions["Cancel order"] == ("v2", "v9")
    assert versions["Health check"] == (None, None)
