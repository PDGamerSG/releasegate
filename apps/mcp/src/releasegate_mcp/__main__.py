"""Run the MCP server: ``python -m releasegate_mcp [--transport stdio|http]``.

stdio is for a desktop client that starts the server itself. http serves streamable
HTTP at ``/mcp`` on ``RG_MCP_HOST:RG_MCP_PORT``; off localhost it requires
``RG_MCP_TOKEN`` and every request must carry it as a bearer token.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

from releasegate_mcp import __version__
from releasegate_mcp.auth import BearerTokenGate
from releasegate_mcp.server import build_server
from releasegate_mcp.settings import McpSettings


def http_app(settings: McpSettings) -> ASGIApp:
    """The streamable HTTP app at ``/mcp`` with ``/healthz``, behind the token gate when
    a token is set. Refuses to listen off localhost without a token."""
    token = settings.mcp_token.get_secret_value() if settings.mcp_token else None
    if token is None and not settings.local_only:
        raise SystemExit(
            f"refusing to serve MCP on {settings.mcp_host} without RG_MCP_TOKEN; "
            "set a token or bind 127.0.0.1"
        )
    mcp = build_server(settings, warm=True)

    @mcp.custom_route("/healthz", methods=["GET"], include_in_schema=False)
    async def healthz(request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return JSONResponse({"status": "ok", "version": __version__})

    app = mcp.streamable_http_app(host=settings.mcp_host)
    return BearerTokenGate(app, token) if token else app


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="releasegate_mcp", description=__doc__)
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    args = parser.parse_args(argv)
    settings = McpSettings()
    # stdout carries the protocol on stdio, so logs go to stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")
    if args.transport == "stdio":
        build_server(settings, warm=True).run("stdio")
        return 0
    uvicorn.run(http_app(settings), host=settings.mcp_host, port=settings.mcp_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
