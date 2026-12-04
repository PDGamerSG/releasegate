"""Request ids: one per request, echoed in ``X-Request-ID`` and in every problem document.

A caller may send its own ``X-Request-ID`` to correlate logs across services. It is kept
when it is a short token of safe characters; anything else is replaced, so a header
cannot inject text into logs. Otherwise a new ``req_`` id is minted.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from releasegate_core.ids import IdPrefix, new_id

HEADER = "X-Request-ID"
_SAFE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)
"""The id of the request being served, for log records and error documents."""


def accept_request_id(value: str | None) -> str:
    """The caller's id when it is safe, else a new ``req_`` id."""
    if value is not None and _SAFE.match(value):
        return value
    return new_id(IdPrefix.REQUEST)


def request_id_of(request: Request) -> str:
    """The id assigned to ``request`` by :class:`RequestIdMiddleware`."""
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else accept_request_id(None)


class RequestIdMiddleware:
    """Pure ASGI middleware, so streaming responses and lifespan events pass untouched."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming: str | None = None
        for name, value in scope.get("headers", []):
            if name.lower() == HEADER.lower().encode():
                incoming = value.decode("latin-1")
                break
        request_id = accept_request_id(incoming)
        scope.setdefault("state", {})["request_id"] = request_id
        token = current_request_id.set(request_id)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"
                ]
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            current_request_id.reset(token)


__all__ = [
    "HEADER",
    "RequestIdMiddleware",
    "accept_request_id",
    "current_request_id",
    "request_id_of",
]
