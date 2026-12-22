import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ImportSource(StrEnum):
    FILE = "file"
    PASTE = "paste"


class Collection(TimestampMixin, Base):
    """An imported Postman collection, owned by one user.

    The current collection is this row's `raw` JSON plus its items (`CollectionItem`).
    `original_json` keeps the file as imported, separately.
    """

    __tablename__ = "collections"
    __table_args__ = (CheckConstraint("source IN ('file', 'paste')", name="source"),)

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    # info._postman_id from the file. Not unique: the same collection may be imported again.
    postman_id: Mapped[str | None] = mapped_column(Text)
    source: Mapped[ImportSource] = mapped_column(String(16))
    source_filename: Mapped[str | None] = mapped_column(String(255))
    # The collection's own JSON (info, auth, variables, scripts) without its items. Edited along
    # with the items; together they make up the current collection.
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The collection exactly as imported, so edits can be compared with it or rolled back to it.
    # A database trigger rejects any change to it. Large, so only loaded when asked for.
    original_json: Mapped[dict[str, Any]] = mapped_column(JSONB, deferred=True)
