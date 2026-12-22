"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator
from typing import Annotated

import httpx2 as httpx
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.clients.gemini import ChatModels
from app.core.config import Settings
from app.models.user import User
from app.rag.embeddings import Embedder
from app.services import user_service


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with session_factory() as session:
        yield session


def get_runner_client(request: Request) -> httpx.AsyncClient:
    runner_client: httpx.AsyncClient = request.app.state.runner_client
    return runner_client


def get_app_settings(request: Request) -> Settings:
    # The settings the app was created with, so tests can run with their own.
    settings: Settings = request.app.state.settings
    return settings


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    # For work that outlives the request's own session, such as saving a streamed answer.
    session_factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    return session_factory


def get_embedder(request: Request) -> Embedder:
    embedder: Embedder = request.app.state.embedder
    return embedder


def get_chat_models(request: Request) -> ChatModels | None:
    # None when GEMINI_API_KEY is not set.
    chat_models: ChatModels | None = request.app.state.chat_models
    return chat_models


DbSession = Annotated[AsyncSession, Depends(get_db_session)]
RunnerClient = Annotated[httpx.AsyncClient, Depends(get_runner_client)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
ChatModelsDep = Annotated[ChatModels | None, Depends(get_chat_models)]


async def get_current_user(session: DbSession) -> User:
    """The one place that decides who is calling.

    CollectIQ is single-user for now, so this returns the seeded default user.
    Real authentication should replace only this function.
    """
    return await user_service.get_default_user(session)


CurrentUser = Annotated[User, Depends(get_current_user)]
