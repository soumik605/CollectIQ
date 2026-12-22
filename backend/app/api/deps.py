"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator
from typing import Annotated

import httpx2 as httpx
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.user import User
from app.services import user_service


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def get_runner_client(request: Request) -> httpx.AsyncClient:
    runner_client: httpx.AsyncClient = request.app.state.runner_client
    return runner_client


DbSession = Annotated[AsyncSession, Depends(get_db_session)]
RunnerClient = Annotated[httpx.AsyncClient, Depends(get_runner_client)]


async def get_current_user(session: DbSession) -> User:
    """The one place that decides who is calling.

    CollectIQ is single-user for now, so this returns the seeded default user.
    Real authentication should replace only this function.
    """
    return await user_service.get_default_user(session)


CurrentUser = Annotated[User, Depends(get_current_user)]
