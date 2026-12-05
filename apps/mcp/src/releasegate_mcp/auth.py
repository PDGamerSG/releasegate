"""Bearer-token check for the streamable HTTP transport.

A plain ASGI wrapper, so streamed responses pass through untouched. Lifespan events
and the health route are not checked; every other HTTP request must carry
``Authorization: Bearer <RG_MCP_TOKEN>``.
"""

from __future__ import annotations

import hmac
import json

from starlette.types import ASGIApp, Receive, Scope, Send

OPEN_PATHS = frozenset({"/healthz"})


class BearerTokenGate:
    """Refuses HTTP requests whose bearer token is not ``token``, with a 401."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        if not token:
            raise ValueError("an empty token would let every request in")
        self.app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") in OPEN_PATHS:
            await self.app(scope, receive, send)
            return
        given = dict(scope.get("headers") or []).get(b"authorization", b"")
        if hmac.compare_digest(given, self._expected):
            await self.app(scope, receive, send)
            return
        body = json.dumps({"error": "unauthorized", "detail": "A valid bearer token is required."})
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b'Bearer realm="releasegate-mcp"'),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body.encode()})


__all__ = ["OPEN_PATHS", "BearerTokenGate"]
