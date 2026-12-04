"""Liveness and readiness probes.

``/healthz`` answers whenever the process can serve HTTP and touches no dependency, so
an orchestrator restarts the process only when the process itself is stuck.

``/readyz`` checks what a request needs: the database answers ``SELECT 1`` and the object
store is reachable. Each check is bounded by a timeout and reported by name. When one
fails the probe answers 503 as a problem document, so a load balancer stops sending
traffic without the process being restarted.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from releasegate_api.problems import MEDIA_TYPE, TYPE_BASE, Problem
from releasegate_api.request_id import request_id_of
from releasegate_api.resources import Resources, get_resources
from releasegate_api.version import SERVICE_NAME, service_version
from releasegate_core.storage import make_s3_client

router = APIRouter(tags=["health"])


class HealthReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok"] = "ok"
    service: str
    version: str


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    ok: bool
    duration_ms: float
    detail: str | None = None


class ReadinessReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ready", "not_ready"]
    service: str
    version: str
    checks: list[CheckResult]


@router.get(
    "/healthz",
    summary="Liveness probe",
    description="Answers while the process can serve requests. Checks no dependency.",
)
async def healthz() -> HealthReport:
    return HealthReport(service=SERVICE_NAME, version=service_version())


def _check_database(resources: Resources) -> None:
    with resources.engine.connect() as connection:
        connection.execute(text("SELECT 1"))


def _check_storage(resources: Resources) -> None:
    settings = resources.settings
    if settings.storage_backend == "local":
        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        probe = settings.storage_dir / ".ready"
        probe.write_bytes(b"ok")
        probe.unlink()
        return
    client = make_s3_client(
        settings.s3_endpoint_url,
        settings.s3_access_key_id,
        settings.s3_secret_access_key.get_secret_value(),
        settings.s3_region,
        timeout_s=settings.readiness_timeout_s,
    )
    client.head_bucket(Bucket=settings.s3_bucket)


async def _run(name: str, check: Callable[[Resources], None], resources: Resources) -> CheckResult:
    timeout = resources.settings.readiness_timeout_s
    started = time.perf_counter()
    try:
        await asyncio.wait_for(asyncio.to_thread(check, resources), timeout=timeout)
    except TimeoutError:
        detail: str | None = f"no answer within {timeout} s"
        ok = False
    except Exception as error:  # a probe reports every failure instead of raising
        detail = type(error).__name__
        ok = False
    else:
        detail = None
        ok = True
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    return CheckResult(name=name, ok=ok, duration_ms=elapsed, detail=detail)


@router.get(
    "/readyz",
    summary="Readiness probe",
    description="Checks the database and the object store. Answers 503 when either fails.",
    response_model=ReadinessReport,
    responses={503: {"model": Problem, "content": {MEDIA_TYPE: {}}}},
)
async def readyz(
    request: Request, resources: Annotated[Resources, Depends(get_resources)]
) -> ReadinessReport | JSONResponse:  # 503 is sent as a problem document
    checks = list(
        await asyncio.gather(
            _run("database", _check_database, resources),
            _run("storage", _check_storage, resources),
        )
    )
    if all(check.ok for check in checks):
        return ReadinessReport(
            status="ready", service=SERVICE_NAME, version=service_version(), checks=checks
        )
    failed = ", ".join(check.name for check in checks if not check.ok)
    body = Problem(
        type=TYPE_BASE + "not-ready",
        title="Service not ready",
        status=503,
        detail=f"Failed checks: {failed}.",
        instance=request.url.path,
        request_id=request_id_of(request),
    ).model_dump(mode="json", exclude_none=True)
    body["checks"] = [check.model_dump(mode="json") for check in checks]
    return JSONResponse(body, status_code=503, media_type=MEDIA_TYPE)
