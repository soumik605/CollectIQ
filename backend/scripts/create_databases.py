"""Create the app and test databases on a local PostgreSQL server if they do not exist yet.

Usage (from backend/): uv run python -m scripts.create_databases
"""

import asyncio

from sqlalchemy import make_url, text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def create_database_if_missing(url: URL) -> None:
    database = url.database
    if not database:
        raise ValueError("The database URL has no database name.")

    # CREATE DATABASE cannot run inside a transaction, hence AUTOCOMMIT.
    admin_engine = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": database}
            )
            if exists:
                print(f"Database '{database}' already exists.")  # noqa: T201
                return
            quoted_name = connection.dialect.identifier_preparer.quote(database)
            await connection.execute(text(f"CREATE DATABASE {quoted_name}"))
            print(f"Created database '{database}'.")  # noqa: T201
    finally:
        await admin_engine.dispose()


async def main() -> None:
    settings = get_settings()
    urls = [settings.database_url, settings.test_database_url]
    for url in urls:
        if url is not None:
            await create_database_if_missing(make_url(url.get_secret_value()))


if __name__ == "__main__":
    asyncio.run(main())
