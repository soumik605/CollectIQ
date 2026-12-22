"""Shared test fixtures.

Tests that touch PostgreSQL use TEST_DATABASE_URL. Its schema is dropped and rebuilt by running
every migration at the start of each test run, so migrations are checked against an empty
database every time.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.db.session import create_session_factory
from app.main import create_app
from tests.helpers import build_client, runner_is_up

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    settings = get_settings()
    if settings.test_database_url is None:
        pytest.fail("TEST_DATABASE_URL is not set. Add it to the root .env file.")
    return settings.model_copy(
        update={
            "app_env": "test",
            "database_url": settings.test_database_url,
            "cors_origins": ["http://localhost:4200"],
            # Tests never call Gemini: chat tests replace the models with fakes.
            "gemini_api_key": None,
        }
    )


async def _reset_schema(database_url: str) -> None:
    engine = create_async_engine(database_url)
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


@pytest.fixture(scope="session")
def migrated_database(test_settings: Settings) -> str:
    database_url = test_settings.database_url.get_secret_value()
    asyncio.run(_reset_schema(database_url))

    alembic_config = Config(BACKEND_DIR / "alembic.ini")
    alembic_config.attributes["database_url"] = database_url
    alembic_config.attributes["configure_logger"] = False
    command.upgrade(alembic_config, "head")
    return database_url


@pytest.fixture
async def session_factory(
    migrated_database: str,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(migrated_database)
    yield create_session_factory(engine)
    await engine.dispose()


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    return create_app(test_settings)


@pytest.fixture
def client(app: FastAPI, test_settings: Settings, migrated_database: str) -> Iterator[TestClient]:
    with build_client(app, test_settings, runner_is_up) as test_client:
        yield test_client
