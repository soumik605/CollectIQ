import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.rag.documents import DocumentKind
from app.rag.embeddings import EMBEDDING_DIMENSIONS


class KnowledgeDocument(TimestampMixin, Base):
    """A redacted piece of text about a collection, folder or request, with its embedding.

    Documents are derived data: the collection's JSON stays the source of truth, and documents
    are rebuilt whenever `source_hash` no longer matches what they were built from. Documents of
    one item (or, with no item, of the collection itself) are replaced together.
    """

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint("kind IN ('collection', 'folder', 'api', 'api_detail')", name="kind"),
        Index("ix_knowledge_documents_collection_id_item_id", "collection_id", "item_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    collection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE")
    )
    # The folder or request it describes; None for the collection's own documents.
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("collection_items.id", ondelete="CASCADE")
    )
    kind: Mapped[DocumentKind] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(Integer)  # order within its item's documents
    title: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # Fingerprint of the JSON and metadata the documents were built from.
    source_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
