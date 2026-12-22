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
    """An imported Postman collection, owned by one user."""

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
    # info._postman_id from the file. Not unique: the same collection may be imported again.
    postman_id: Mapped[str | None] = mapped_column(Text)
    source: Mapped[ImportSource] = mapped_column(String(16))
    source_filename: Mapped[str | None] = mapped_column(String(255))
    # The collection exactly as imported. Never modified, so edits can always be compared with
    # or rolled back to the original.
    original_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
