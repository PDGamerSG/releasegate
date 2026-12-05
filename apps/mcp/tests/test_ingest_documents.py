"""The ingest_documents tool (tool 1) over an in-memory MCP session."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.records import PackageRecords
from releasegate_mcp.server import MAX_INGEST_FILES, build_server

from .conftest import SYNTHETIC, b64, call, error_text, make_settings

GEN_1 = SYNTHETIC / "ALPHA" / "GEN-1"


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _upload(path: Path) -> dict[str, str]:
    return {"file_name": path.name, "content_base64": b64(path)}


def _arguments(files: list[dict[str, str]], **extra: Any) -> dict[str, Any]:
    return {
        "project_id": "ALPHA",
        "package_id": "GEN-1",
        "as_of": "2026-12-07T12:00:00Z",
        "files": files,
        **extra,
    }


def test_ingest_reads_a_package_into_records(server: MCPServer) -> None:
    files = [_upload(p) for p in sorted(GEN_1.iterdir())]
    result = call(server, "ingest_documents", _arguments(files, synthetic_data=True))
    assert not result.is_error, result.content
    out = result.structured_content
    assert out is not None
    envelope = out["envelope"]
    assert envelope["schema"] == "releasegate/1.0"
    assert envelope["tool"] == "ingest_documents"
    assert envelope["status"] == "ok"
    records = PackageRecords.model_validate(out["result"]["records"])
    assert records.package_type.value == "generator"
    assert records.synthetic_data is True
    assert [r.po_number.value for r in records.po_revisions] == ["PO-ALPHA-1015"]
    assert [n.note_number for n in records.review_notes] == ["1"]
    (closure,) = records.note_closures
    assert closure.closes is True
    assert {f["file_name"] for f in out["result"]["files"]} == {p.name for p in GEN_1.iterdir()}


def test_records_from_ingest_feed_the_package_tools(server: MCPServer) -> None:
    files = [_upload(p) for p in sorted(GEN_1.iterdir())]
    out = call(server, "ingest_documents", _arguments(files)).structured_content
    assert out is not None
    notes = call(server, "track_review_notes", {"records": out["result"]["records"]})
    assert not notes.is_error, notes.content
    assert notes.structured_content is not None
    assert notes.structured_content["tool"] == "track_review_notes"


def test_duplicate_and_unknown_files_are_reported(server: MCPServer) -> None:
    po = GEN_1 / "PO-ALPHA-1015_rev0.pdf"
    files = [
        _upload(po),
        {"file_name": "copy of the order.pdf", "content_base64": b64(po)},
        {"file_name": "photo.jpg", "content_base64": base64.b64encode(b"\xff\xd8\xff").decode()},
    ]
    out = call(server, "ingest_documents", _arguments(files)).structured_content
    assert out is not None
    assert out["envelope"]["status"] == "needs_human"
    assert out["envelope"]["handoff"]["role"] == "document_controller"
    reports = {f["file_name"]: f for f in out["result"]["files"]}
    assert reports["copy of the order.pdf"]["duplicate_of"] == reports[po.name]["doc_id"]
    assert [u["file_name"] for u in out["result"]["unknown"]] == ["photo.jpg"]
    assert len(out["result"]["records"]["po_revisions"]) == 1


def test_an_unknown_package_type_is_refused_not_guessed(server: MCPServer) -> None:
    files = [_upload(GEN_1 / "gen-1-comment-1-2.eml")]
    message = error_text(call(server, "ingest_documents", _arguments(files, package_id="Lot 7")))
    assert "package_type" in message


def test_as_of_without_a_zone_and_bad_files_are_refused(server: MCPServer) -> None:
    files = [_upload(GEN_1 / "gen-1-comment-1-2.eml")]
    naive = call(server, "ingest_documents", _arguments(files, as_of="2026-12-07T12:00:00"))
    assert naive.is_error
    bad = [{"file_name": "x.pdf", "content_base64": "not base64!"}]
    assert "base64" in error_text(call(server, "ingest_documents", _arguments(bad)))
    too_many = [_upload(GEN_1 / "gen-1-comment-1-2.eml")] * (MAX_INGEST_FILES + 1)
    assert call(server, "ingest_documents", _arguments(too_many)).is_error
