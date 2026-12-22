"""Importing this package registers every model on Base.metadata, which Alembic relies on."""

from app.models.collection import Collection
from app.models.user import User

__all__ = ["Collection", "User"]
