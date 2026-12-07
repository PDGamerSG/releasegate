"""estimate_lead_time over MCP: the ranges, the hand-off when there are too few quotes,
a target quote compared with the others, and refused input as tool errors."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from mcp.client import Client
from mcp.server import MCPServer

from releasegate_core.enums import ClockBasis, PackageType, WeekType
from releasegate_core.evidence import Evidence
from releasegate_core.records import Grounded, PackageRecords, Quote
from releasegate_mcp.server import build_server

from .conftest import call, error_text, make_settings

AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
LEADS = [(30, 36), (34, 40), (38, 44), (40, 48), (44, 52)]


def g[T](value: T, doc_id: str, quote: str) -> Grounded[T]:
    evidence = Evidence(
        doc_id=doc_id, sha256=hashlib.sha256(doc_id.encode()).hexdigest(), page=1, quote=quote
    )
    return Grounded[T](value=value, evidence=evidence)


def records(number: int, low: int, high: int, *, basis: bool = True) -> dict[str, Any]:
    tag = f"XFMR-{number:02d}"
    doc = f"quote-{number:02d}"
    quote = Quote(
        doc_id=doc,
        package_tag=g(tag, doc, tag),
        lead_time_min_weeks=g(Decimal(low), doc, f"{low}-{high} working weeks"),
        lead_time_max_weeks=g(Decimal(high), doc, f"{low}-{high} working weeks"),
        clock_basis=g(ClockBasis.ARO, doc, "after receipt of order") if basis else None,
        week_type=g(WeekType.WORKING, doc, "working weeks"),
    )
    package = PackageRecords(
        project_id="ALPHA",
        package_id=tag,
        package_type=PackageType.TRANSFORMER,
        as_of=AS_OF,
        synthetic_data=True,
        quotes=[quote],
    )
    return package.model_dump(mode="json")


def history(count: int = 5) -> list[dict[str, Any]]:
    return [records(n, low, high) for n, (low, high) in enumerate(LEADS[:count], start=1)]


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def test_the_tool_returns_cited_ranges(server: MCPServer) -> None:
    result = call(server, "estimate_lead_time", {"records": history(), "as_of": AS_OF.isoformat()})
    assert not result.is_error
    served = result.structured_content
    assert served is not None
    [found] = served["ranges"]
    assert found["status"] == "ok"
    assert (found["package_type"], found["clock_basis"], found["week_type"]) == (
        "transformer",
        "aro",
        "working",
    )
    assert found["typical_low"]["weeks"] == "38"
    assert found["typical_high"]["evidence"]["quote"] == "38-44 working weeks"
    assert served["synthetic_data"] is True


def test_too_few_quotes_and_an_unclear_quote_are_reported(server: MCPServer) -> None:
    packages = [*history(3), records(9, 20, 24, basis=False)]
    result = call(server, "estimate_lead_time", {"records": packages, "as_of": AS_OF.isoformat()})
    served = result.structured_content
    assert served is not None
    [found] = served["ranges"]
    assert found["status"] == "needs_human"
    assert found["handoff"]["role"] == "procurement_manager"
    [skipped] = served["skipped"]
    assert skipped["package_id"] == "XFMR-09"
    assert "what starts the lead-time clock" in skipped["reason"]


def test_a_target_quote_is_compared(server: MCPServer) -> None:
    arguments = {
        "records": [*history(), records(9, 20, 24)],
        "as_of": AS_OF.isoformat(),
        "package_type": "transformer",
        "target": {"project_id": "ALPHA", "package_id": "XFMR-09"},
    }
    served = call(server, "estimate_lead_time", arguments).structured_content
    assert served is not None
    assert served["comparison"]["position"] == "shorter_than_history"
    assert served["comparison"]["handoff"]["role"] == "buyer"
    assert served["ranges"][0]["sample_size"] == 5


def test_a_target_that_was_not_sent_is_a_tool_error(server: MCPServer) -> None:
    arguments = {
        "records": history(),
        "as_of": AS_OF.isoformat(),
        "target": {"project_id": "ALPHA", "package_id": "XFMR-77"},
    }
    assert "not among the records" in error_text(call(server, "estimate_lead_time", arguments))


def test_the_tool_advertises_its_output_schema(server: MCPServer) -> None:
    async def listed() -> Any:
        async with Client(server) as client:
            tools = (await client.list_tools()).tools
            return next(t for t in tools if t.name == "estimate_lead_time")

    tool = asyncio.run(listed())
    assert tool.output_schema is not None
    assert {"ranges", "skipped", "comparison", "method"} <= set(tool.output_schema["properties"])
    assert "never an average" in (tool.description or "")
