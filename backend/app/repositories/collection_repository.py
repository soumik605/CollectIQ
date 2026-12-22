import uuid
from collections.abc import Sequence
from dataclasses import dataclass, fields

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection import Collection
from app.models.collection_item import CollectionItem


@dataclass(frozen=True, slots=True)
class NewCollectionItem:
    """A collection_items row ready for bulk loading. `raw` is already serialized JSON text."""

    id: uuid.UUID
    collection_id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: str
    position: int
    name: str
    postman_id: str | None
    source_path: str | None
    description: str | None
    method: str | None
    url: str | None
    path: str | None
    raw: str


_NEW_ITEM_COLUMNS = [field.name for field in fields(NewCollectionItem)]


class CollectionRepository:
    """Database access for collections and their items. Callers decide when to commit."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, collection: Collection) -> Collection:
        self._session.add(collection)
        await self._session.flush()
        return collection

    async def add_items(self, items: Sequence[NewCollectionItem]) -> None:
        """Bulk-load items with PostgreSQL COPY, inside the session's transaction.

        COPY loads tens of thousands of rows in under a second, where INSERT takes minutes.
        """
        if not items:
            return
        connection = await self._session.connection()
        asyncpg_connection = (await connection.get_raw_connection()).driver_connection
        if asyncpg_connection is None:
            raise RuntimeError("The database connection was closed.")
        # SQLAlchemy's asyncpg dialect registers a JSONB codec that takes JSON text.
        await asyncpg_connection.copy_records_to_table(
            CollectionItem.__tablename__,
            columns=_NEW_ITEM_COLUMNS,
            records=[
                tuple(getattr(item, column) for column in _NEW_ITEM_COLUMNS) for item in items
            ],
        )
