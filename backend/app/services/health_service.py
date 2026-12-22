import asyncio
import time
from typing import Literal

import httpx2 as httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.schemas.health import DependencyCheck, ReadinessChecks, ReadinessResponse

logger = get_logger(__name__)


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


async def check_database(session: AsyncSession) -> DependencyCheck:
    started = time.perf_counter()
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:  # any failure means the database cannot be used
        logger.warning("database_check_failed", error_type=type(exc).__name__, error=str(exc))
        # Details stay in the logs; clients get a generic message.
        return DependencyCheck(status="down", message="Database is not reachable.")
    return DependencyCheck(status="up", latency_ms=_elapsed_ms(started))


async def check_runner(runner_client: httpx.AsyncClient) -> DependencyCheck:
    started = time.perf_counter()
    try:
        response = await runner_client.get("/health/live")
    except httpx.HTTPError as exc:
        logger.warning("runner_check_failed", error_type=type(exc).__name__, error=str(exc))
        return DependencyCheck(status="down", message="Runner is not reachable.")

    if response.is_success:
        return DependencyCheck(status="up", latency_ms=_elapsed_ms(started))
    logger.warning("runner_check_failed", status_code=response.status_code)
    return DependencyCheck(
        status="down", message=f"Runner responded with HTTP {response.status_code}."
    )


async def check_readiness(
    session: AsyncSession, runner_client: httpx.AsyncClient
) -> ReadinessResponse:
    database, runner = await asyncio.gather(check_database(session), check_runner(runner_client))
    # The runner is only needed for executing requests, so it does not decide readiness.
    status: Literal["ready", "not_ready"] = "ready" if database.status == "up" else "not_ready"
    return ReadinessResponse(
        status=status, checks=ReadinessChecks(database=database, runner=runner)
    )
