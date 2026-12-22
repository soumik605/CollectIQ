from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConfigurationError
from app.models.user import User
from app.repositories.user_repository import UserRepository

# Seeded by the first migration. The app is single-user until real authentication arrives.
DEFAULT_USER_EMAIL = "default@collectiq.local"


async def get_default_user(session: AsyncSession) -> User:
    user = await UserRepository(session).get_by_email(DEFAULT_USER_EMAIL)
    if user is None:
        raise ConfigurationError("The default user is missing. Run the database migrations.")
    return user
