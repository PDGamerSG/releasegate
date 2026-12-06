"""Shared helpers: settings that never reach a real graph, and a one-call MCP client."""

from __future__ import annotations

import asyncio
import base64
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.server import MCPServer
from mcp.types import CallToolResult

from releasegate_core.enums import PackageType
from releasegate_core.ids import content_id
from releasegate_core.records import PackageRecords, PoRevision
from releasegate_docai.extract.po import read_purchase_order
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
        "revision_comparison_enabled": False,
        "executive_brief_enabled": False,
        "release_evidence_enabled": False,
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


def po_chain() -> list[PoRevision]:
    """The four revisions of PO-ALPHA-1001, read from their synthetic PDFs."""
    chain: list[PoRevision] = []
    for path in sorted(SWGR_A.glob("PO-ALPHA-1001_rev*.pdf")):
        data = path.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        read = read_purchase_order(
            data, doc_id=content_id(sha256), sha256=sha256, package_type=PackageType.SWITCHGEAR
        )
        assert read.record is not None
        chain.append(read.record)
    return chain


def swgr_a_records() -> PackageRecords:
    """SWGR-A as of 4 Dec 2026 with its four PO revisions and no submittal yet."""
    return PackageRecords(
        project_id="ALPHA",
        package_id="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        as_of=datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
        synthetic_data=True,
        po_revisions=po_chain(),
    )
