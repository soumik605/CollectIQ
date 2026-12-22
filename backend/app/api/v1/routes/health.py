from http import HTTPStatus

from fastapi import APIRouter, Response

from app.api.deps import DbSession, RunnerClient
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services import health_service

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness() -> LivenessResponse:
    """The backend process is running. Checks nothing else."""
    return LivenessResponse(service="backend")


@router.get(
    "/ready",
    response_model_exclude_none=True,
    responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def readiness(
    response: Response, session: DbSession, runner_client: RunnerClient
) -> ReadinessResponse:
    """The backend can serve requests: PostgreSQL answers. Also reports whether the runner is up."""
    report = await health_service.check_readiness(session, runner_client)
    if report.status == "not_ready":
        response.status_code = HTTPStatus.SERVICE_UNAVAILABLE
    return report
