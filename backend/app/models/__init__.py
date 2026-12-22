"""Importing this package registers every model on Base.metadata, which Alembic relies on."""

from app.models.collection import Collection
from app.models.collection_item import CollectionItem
from app.models.conversation import ChatMessage, Conversation
from app.models.knowledge_document import KnowledgeDocument
from app.models.user import User

__all__ = [
    "ChatMessage",
    "Collection",
    "CollectionItem",
    "Conversation",
    "KnowledgeDocument",
    "User",
]
