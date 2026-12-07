"""Errors as RFC 9457 problem details (``application/problem+json``).

Every error the API returns has the same shape: ``type``, ``title``, ``status``,
``detail`` and ``instance``, plus the ``request_id`` of the request and, for invalid
input, the list of ``errors``. An unexpected failure answers 500 with a generic detail
and logs the request id, route template and exception class.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from releasegate_api.request_id import HEADER, request_id_of

MEDIA_TYPE = "application/problem+json"
TYPE_BASE = "https://releasegate.pallabdas.me/problems/"
"""Problem types are URIs under this base, one per kind of error."""

log = logging.getLogger("releasegate_api.problems")


class FieldError(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    location: list[str | int]
    """Where the bad value is, for example ``["body", "project_id"]``."""
    message: str
    code: str


class Problem(BaseModel):
    """An RFC 9457 problem details document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: str = Field(description="URI that names the kind of problem.")
    title: str = Field(description="Short summary of the kind of problem.")
    status: int = Field(ge=400, le=599)
    detail: str | None = Field(default=None, description="What went wrong in this request.")
    instance: str | None = Field(default=None, description="Path of the request that failed.")
    request_id: str = Field(description="Echoes the X-Request-ID response header.")
    errors: list[FieldError] | None = Field(
        default=None, description="Each invalid input value, for validation problems."
    )


class ProblemError(Exception):
    """Raise from a route to answer with a specific problem type."""

    def __init__(self, status: int, slug: str, detail: str, title: str | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.slug = slug
        self.detail = detail
        self.title = title or HTTPStatus(status).phrase


def _slug(status: int) -> str:
    try:
        return HTTPStatus(status).phrase.lower().replace(" ", "-").replace("'", "")
    except ValueError:
        return "error"


def problem_response(
    request: Request,
    status: int,
    *,
    slug: str | None = None,
    title: str | None = None,
    detail: str | None = None,
    errors: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = "Error"
    problem = Problem(
        type=TYPE_BASE + (slug or _slug(status)),
        title=title or phrase,
        status=status,
        detail=detail,
        instance=request.url.path,
        request_id=request_id_of(request),
        errors=errors,
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status,
        media_type=MEDIA_TYPE,
        headers=dict(headers) if headers is not None else None,
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    detail = exc.detail if isinstance(exc.detail, str) else None
    return problem_response(request, exc.status_code, detail=detail, headers=exc.headers)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    raw: list[dict[str, Any]] = list(exc.errors())
    errors = [
        FieldError(
            location=[part for part in error.get("loc", ()) if isinstance(part, str | int)],
            message=str(error.get("msg", "invalid value")),
            code=str(error.get("type", "invalid")),
        )
        for error in raw
    ]
    return problem_response(
        request,
        422,
        slug="validation-error",
        title="Invalid request",
        detail="One or more values in the request are invalid.",
        errors=errors,
    )


async def _api_problem(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProblemError)
    return problem_response(request, exc.status, slug=exc.slug, title=exc.title, detail=exc.detail)


def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    request_id = request_id_of(request)
    route = getattr(request.scope.get("route"), "path", "<unmatched>")
    exception_class = type(exc).__name__
    log.error(
        "unhandled error request_id=%s route=%s exception_class=%s",
        request_id,
        route,
        exception_class,
        extra={"request_id": request_id, "route": route, "exception_class": exception_class},
    )
    return problem_response(
        request,
        500,
        slug="internal-error",
        detail="The server failed to handle this request. Quote the request id when reporting it.",
        headers={HEADER: request_id},
    )


class _UnexpectedErrors:
    """Handle request failures before Starlette can re-raise them to the server logger."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def track_start(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, track_start)
            return
        except Exception as exc:
            response = _unexpected(Request(scope), exc)
        if started:
            # Signal a truncated response without exposing the underlying exception.
            raise RuntimeError("Response failed after it started")
        await response(scope, receive, send)


def install_problem_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(ProblemError, _api_problem)
    app.add_middleware(_UnexpectedErrors)


PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    "4XX": {"model": Problem, "description": "Client error", "content": {MEDIA_TYPE: {}}},
    "5XX": {"model": Problem, "description": "Server error", "content": {MEDIA_TYPE: {}}},
}
"""OpenAPI ``responses`` entry that documents the problem shape on every route."""


__all__ = [
    "MEDIA_TYPE",
    "PROBLEM_RESPONSES",
    "FieldError",
    "Problem",
    "ProblemError",
    "install_problem_handlers",
    "problem_response",
]
