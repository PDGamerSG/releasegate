"""Shared helpers: settings that never reach a real graph, and a one-call MCP client."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.server import MCPServer
from mcp.types import CallToolResult

from releasegate_mcp.settings import McpSettings

ROOT = Path(__file__).resolve().parents[3]
POLICIES = ROOT / "policies"
SYNTHETIC = ROOT / "data" / "synthetic"
SWGR_A = SYNTHETIC / "ALPHA" / "SWGR-A"


def make_settings(**overrides: object) -> McpSettings:
    """Settings with no Neo4j, the repository's policies and synthetic folders."""
    values: dict[str, object] = {
        "neo4j_uri": None,
        "neo4j_host": None,
        "mcp_token": None,
        "policies_dir": POLICIES,
        "corpus_dir": SYNTHETIC,
    }
    values.update(overrides)
    return McpSettings.model_validate(values)


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def call(server: MCPServer, tool: str, arguments: dict[str, Any] | None = None) -> CallToolResult:
    """Call one tool over an in-memory MCP session."""

    async def run() -> CallToolResult:
        async with Client(server) as client:
            return await client.call_tool(tool, arguments or {})

    return asyncio.run(run())


def error_text(result: CallToolResult) -> str:
    assert result.is_error, result.structured_content
    first = result.content[0]
    return getattr(first, "text", "")
