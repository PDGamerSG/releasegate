"""The document tools: classify_document and extract_purchase_order."""

from __future__ import annotations

import asyncio
import base64
import hashlib

import pytest
from mcp import Client
from mcp.server import MCPServer

from releasegate_core.ids import content_id
from releasegate_mcp.server import build_server

from .conftest import SWGR_A, b64, call, error_text, make_settings

PO_REV3 = SWGR_A / "PO-ALPHA-1001_rev3.pdf"


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def test_every_tool_is_listed_read_only(server: MCPServer) -> None:
    async def listed() -> dict[str, bool | None]:
        async with Client(server) as client:
            tools = (await client.list_tools()).tools
            return {t.name: t.annotations.read_only_hint if t.annotations else None for t in tools}

    names = asyncio.run(listed())
    assert set(names) == {
        "classify_document",
        "extract_purchase_order",
        "ingest_documents",
        "assess_package",
        "resolve_controlling_records",
        "match_configuration",
        "check_authority",
        "track_review_notes",
        "check_release_readiness",
        "compute_release_window",
        "rank_release_priority",
        "estimate_lead_time",
        "draft_actions",
        "calendar_events",
        "graph_overview",
        "graph_project",
        "graph_neighborhood",
        "graph_search",
        "graph_vendors",
        "graph_vendor_scorecard",
        "graph_people",
    }
    assert all(names.values())


def test_classify_reads_a_purchase_order(server: MCPServer) -> None:
    result = call(
        server, "classify_document", {"file_name": PO_REV3.name, "content_base64": b64(PO_REV3)}
    )
    assert not result.is_error
    out = result.structured_content
    assert out is not None
    sha256 = hashlib.sha256(PO_REV3.read_bytes()).hexdigest()
    assert out["sha256"] == sha256
    assert out["doc_id"] == content_id(sha256)
    assert out["classification"]["doc_type"] == "purchase_order"
    assert out["needs_human"] is False
    assert "PURCHASE ORDER" in out["classification"]["evidence"]


def test_classify_text_it_cannot_place_needs_a_person(server: MCPServer) -> None:
    content = base64.b64encode(b"lorem ipsum dolor sit amet").decode()
    result = call(
        server, "classify_document", {"file_name": "notes.txt", "content_base64": content}
    )
    out = result.structured_content
    assert out is not None
    assert out["classification"]["doc_type"] == "unknown"
    assert out["needs_human"] is True


def test_bad_base64_is_refused(server: MCPServer) -> None:
    result = call(
        server, "classify_document", {"file_name": "x.pdf", "content_base64": "not base64!"}
    )
    assert "not valid base64" in error_text(result)


def test_extract_keeps_only_grounded_values(server: MCPServer) -> None:
    result = call(
        server,
        "extract_purchase_order",
        {"file_name": PO_REV3.name, "content_base64": b64(PO_REV3), "package_type": "switchgear"},
    )
    out = result.structured_content
    assert out is not None
    assert out["status"] == "read"
    record = out["record"]
    assert record["po_number"]["value"] == "PO-ALPHA-1001"
    assert record["revision"]["value"] == "3"
    for name in ("po_number", "revision"):
        evidence = record[name]["evidence"]
        assert evidence["sha256"] == out["sha256"]
        assert evidence["page"] >= 1
        assert record[name]["value"] in evidence["quote"]
    assert sum(out["grounding"]["kept"].values()) > 0


def test_extract_refuses_a_file_that_is_not_a_pdf(server: MCPServer) -> None:
    content = base64.b64encode(b"just text, not a PDF").decode()
    result = call(
        server, "extract_purchase_order", {"file_name": "po.pdf", "content_base64": content}
    )
    assert "PDF with a text layer" in error_text(result)


def test_extract_of_a_document_without_a_po_number_needs_a_person(server: MCPServer) -> None:
    transmittal = SWGR_A / "T-0131.pdf"
    result = call(
        server,
        "extract_purchase_order",
        {"file_name": transmittal.name, "content_base64": b64(transmittal)},
    )
    out = result.structured_content
    assert out is not None
    assert out["status"] == "needs_human"
    assert out["record"] is None
    assert out["reason"]
