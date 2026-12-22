"""Detect the API version of every stored request again, keeping versions users assigned.

Run it after importing with an older release or after changing the rules in
`app/postman/versions.py`:  uv run python -m app.commands.detect_versions
"""

import asyncio

from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import create_engine, create_session_factory
from app.models.collection import Collection
from app.services.collection_service import redetect_versions

logger = get_logger(__name__)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            collection_ids = list(await session.scalars(select(Collection.id)))
        # One transaction per collection, so a large one does not hold up the rest.
        for collection_id in collection_ids:
            async with session_factory() as session:
                found = await redetect_versions(session, collection_id)
            logger.info(
                "versions_detected", collection_id=collection_id, requests_with_version=found
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
