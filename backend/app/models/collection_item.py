import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.postman.models import ItemKind


class CollectionItem(TimestampMixin, Base):
    """A folder or request of a collection, kept in its original order and nesting.

    `raw` is the item's own JSON without its child items and is the source of truth for it. The
    other columns copy what queries filter and sort on, such as the method and path.

    A request's version is the one the user assigned, if any, otherwise the detected one
    (`app/postman/versions.py`). Archiving hides a request from browsing and search without
    changing its JSON.
    """

    __tablename__ = "collection_items"
    __table_args__ = (
        CheckConstraint("kind IN ('folder', 'request')", name="kind"),
        CheckConstraint("(kind = 'request') = (method IS NOT NULL)", name="method_on_requests"),
        CheckConstraint("version_source IN ('url', 'name', 'folder')", name="version_source"),
        Index("ix_collection_items_collection_id_version", "collection_id", "version"),
    )
    # Read back the computed `version` and `updated_at` after an update; with async sessions,
    # loading them later would need IO in an unexpected place.
    __mapper_args__ = {"eager_defaults": True}  # noqa: RUF012 - read by SQLAlchemy, never mutated

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    collection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), index=True
    )
    # The folder it is in; None at the top level of the collection.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("collection_items.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ItemKind] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(Integer)  # order among its siblings
    name: Mapped[str] = mapped_column(Text)
    postman_id: Mapped[str | None] = mapped_column(Text)  # the item's "id" in the file
    # Where the item was in the imported JSON, e.g. "item[0].item[2]"; None if added later.
    source_path: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # Requests only.
    method: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)  # as written, with {{variables}}
    path: Mapped[str | None] = mapped_column(Text)  # e.g. "/customers/:id"
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, deferred=True)

    # Requests only. What detection found, and how, so the UI can explain it.
    detected_version: Mapped[str | None] = mapped_column(String(32))
    version_source: Mapped[str | None] = mapped_column(String(16))
    version_evidence: Mapped[str | None] = mapped_column(Text)
    # A user's correction. `version_assigned` with no `assigned_version` means "unknown".
    version_assigned: Mapped[bool] = mapped_column(Boolean, server_default=false())
    assigned_version: Mapped[str | None] = mapped_column(String(32))
    # The version in effect, for exact filters.
    version: Mapped[str | None] = mapped_column(
        String(32),
        Computed(
            "CASE WHEN version_assigned THEN assigned_version ELSE detected_version END",
            persisted=True,
        ),
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
