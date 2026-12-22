from typing import Literal

from pydantic import BaseModel


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str


class DependencyCheck(BaseModel):
    status: Literal["up", "down"]
    latency_ms: float | None = None
    message: str | None = None


class ReadinessChecks(BaseModel):
    database: DependencyCheck
    runner: DependencyCheck


class ReadinessResponse(BaseModel):
    """Ready means the backend can serve requests. The runner is reported but not required."""

    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks
