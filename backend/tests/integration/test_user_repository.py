"""Writes to and reads from a real PostgreSQL database."""

import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.user_service import DEFAULT_USER_EMAIL


async def test_user_written_in_one_session_is_read_back_in_another(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    email = f"{uuid.uuid4().hex}@example.com"

    try:
        async with session_factory() as write_session:
            created = await UserRepository(write_session).add(
                User(email=email, display_name="Test User")
            )
            await write_session.commit()

        async with session_factory() as read_session:
            loaded = await UserRepository(read_session).get_by_email(email)

        assert loaded is not None
        assert loaded.id == created.id
        assert loaded.display_name == "Test User"
        assert loaded.created_at is not None
    finally:
        async with session_factory() as cleanup_session:
            await cleanup_session.execute(delete(User).where(User.email == email))
            await cleanup_session.commit()


async def test_migrations_seed_the_default_user(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = await UserRepository(session).get_by_email(DEFAULT_USER_EMAIL)

    assert user is not None
    assert user.display_name == "Default User"
