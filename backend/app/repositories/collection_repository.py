import uuid
from collections.abc import Sequence
from dataclasses import dataclass, fields

from sqlalchemy import ColumnElement, RowMapping, ScalarSelect, Select, func, literal, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, undefer

from app.models.collection import Collection
from app.models.collection_item import CollectionItem
from app.postman.models import ItemKind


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
    detected_version: str | None
    version_source: str | None
    version_evidence: str | None


_NEW_ITEM_COLUMNS = [field.name for field in fields(NewCollectionItem)]


@dataclass(frozen=True)
class CollectionWithCounts:
    collection: Collection
    request_count: int  # not archived
    archived_count: int
    folder_count: int


@dataclass(frozen=True, slots=True)
class DetectedVersionRow:
    item_id: uuid.UUID
    version: str | None
    source: str | None
    evidence: str | None


_IS_REQUEST = CollectionItem.kind == ItemKind.REQUEST
_IS_ARCHIVED = CollectionItem.archived_at.is_not(None)
# What browsing (and later search) shows: every folder, and requests that are not archived.
_IS_VISIBLE = ~_IS_REQUEST | CollectionItem.archived_at.is_(None)


def _count_where(*conditions: ColumnElement[bool]) -> ScalarSelect[int]:
    return (
        select(func.count())
        .where(CollectionItem.collection_id == Collection.id, *conditions)
        .scalar_subquery()
    )


def _select_with_counts() -> Select[Collection, int, int, int]:
    return select(
        Collection,
        _count_where(_IS_REQUEST, ~_IS_ARCHIVED),
        _count_where(_IS_REQUEST, _IS_ARCHIVED),
        _count_where(CollectionItem.kind == ItemKind.FOLDER),
    )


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

    async def list_for_user(self, user_id: uuid.UUID) -> list[CollectionWithCounts]:
        """The user's collections, newest first."""
        result = await self._session.execute(
            _select_with_counts()
            .where(Collection.user_id == user_id)
            .order_by(Collection.created_at.desc())
        )
        return [CollectionWithCounts(*row) for row in result.all()]

    async def get_for_user(
        self, collection_id: uuid.UUID, user_id: uuid.UUID
    ) -> CollectionWithCounts | None:
        result = await self._session.execute(
            _select_with_counts().where(
                Collection.id == collection_id, Collection.user_id == user_id
            )
        )
        row = result.one_or_none()
        return CollectionWithCounts(*row) if row else None

    async def list_item_summaries(self, collection_id: uuid.UUID) -> Sequence[RowMapping]:
        """Every folder and every request that is not archived, without their raw JSON.

        Callers build the tree.
        """
        result = await self._session.execute(
            select(
                CollectionItem.id,
                CollectionItem.parent_id,
                CollectionItem.kind,
                CollectionItem.position,
                CollectionItem.name,
                CollectionItem.method,
                CollectionItem.path,
                CollectionItem.version,
            )
            .where(CollectionItem.collection_id == collection_id, _IS_VISIBLE)
            .order_by(CollectionItem.parent_id, CollectionItem.position)
        )
        return result.mappings().all()

    async def list_archived(self, collection_id: uuid.UUID) -> Sequence[RowMapping]:
        """Archived requests, most recently archived first."""
        result = await self._session.execute(
            select(
                CollectionItem.id,
                CollectionItem.parent_id,
                CollectionItem.name,
                CollectionItem.method,
                CollectionItem.path,
                CollectionItem.version,
                CollectionItem.archived_at,
            )
            .where(CollectionItem.collection_id == collection_id, _IS_REQUEST, _IS_ARCHIVED)
            .order_by(CollectionItem.archived_at.desc(), CollectionItem.name)
        )
        return result.mappings().all()

    async def list_folders(self, collection_id: uuid.UUID) -> Sequence[RowMapping]:
        """Every folder's ID, parent and name."""
        result = await self._session.execute(
            select(CollectionItem.id, CollectionItem.parent_id, CollectionItem.name).where(
                CollectionItem.collection_id == collection_id,
                CollectionItem.kind == ItemKind.FOLDER,
            )
        )
        return result.mappings().all()

    async def list_version_candidates(self, collection_id: uuid.UUID) -> Sequence[RowMapping]:
        """What version detection reads, for every folder and request (archived ones too)."""
        result = await self._session.execute(
            select(
                CollectionItem.id,
                CollectionItem.parent_id,
                CollectionItem.kind,
                CollectionItem.name,
                CollectionItem.path,
            ).where(CollectionItem.collection_id == collection_id)
        )
        return result.mappings().all()

    async def set_detected_versions(self, rows: Sequence[DetectedVersionRow]) -> None:
        """Store newly detected versions in one statement. Assigned versions are kept."""
        if not rows:
            return
        await self._session.execute(
            text(
                """
                UPDATE collection_items AS item
                SET detected_version = found.version,
                    version_source = found.source,
                    version_evidence = found.evidence
                FROM unnest(
                    CAST(:ids AS uuid[]),
                    CAST(:versions AS varchar[]),
                    CAST(:sources AS varchar[]),
                    CAST(:evidence AS text[])
                ) AS found(id, version, source, evidence)
                WHERE item.id = found.id
                """
            ),
            {
                "ids": [row.item_id for row in rows],
                "versions": [row.version for row in rows],
                "sources": [row.source for row in rows],
                "evidence": [row.evidence for row in rows],
            },
        )

    async def get_item(self, collection_id: uuid.UUID, item_id: uuid.UUID) -> CollectionItem | None:
        return await self._session.scalar(
            select(CollectionItem)
            .where(CollectionItem.id == item_id, CollectionItem.collection_id == collection_id)
            .options(undefer(CollectionItem.raw))
        )

    async def folders_above(self, item: CollectionItem) -> list[CollectionItem]:
        """The folders containing the item, outermost first, with their raw JSON."""
        ancestors = (
            select(CollectionItem.id, CollectionItem.parent_id, literal(0).label("depth"))
            .where(CollectionItem.id == item.parent_id)
            .cte("ancestors", recursive=True)
        )
        parent = aliased(CollectionItem)
        ancestors = ancestors.union_all(
            select(parent.id, parent.parent_id, ancestors.c.depth + 1).where(
                parent.id == ancestors.c.parent_id
            )
        )
        folders = await self._session.scalars(
            select(CollectionItem)
            .join(ancestors, CollectionItem.id == ancestors.c.id)
            .options(undefer(CollectionItem.raw))
            .order_by(ancestors.c.depth.desc())
        )
        return list(folders)
