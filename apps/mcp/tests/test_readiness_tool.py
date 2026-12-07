"""check_release_readiness over MCP: a hand-off to verify caller-supplied records."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.records import PackageRecords
from releasegate_docai.ingest import folder_files, ingest_documents
from releasegate_mcp.server import build_server

from .conftest import SYNTHETIC, call, error_text, make_settings, swgr_a_records


@pytest.fixture(scope="module")
def records() -> PackageRecords:
    return swgr_a_records()


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _args(records: PackageRecords) -> dict[str, Any]:
    return {"records": records.model_dump(mode="json", by_alias=True)}


def _verdict(server: MCPServer, records: PackageRecords) -> dict[str, Any]:
    result = call(server, "check_release_readiness", _args(records))
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def test_an_incomplete_caller_snapshot_gets_a_verification_handoff(
    server: MCPServer, records: PackageRecords
) -> None:
    out = _verdict(server, records)
    assert out["schema"] == "releasegate/1.0"
    assert out["tool"] == "check_release_readiness"
    assert out["status"] == "needs_human"
    assert out["handoff"]["role"] == "document_controller"
    assert "assess_package" in out["handoff"]["evidence_needed"]
    assert out["synthetic_data"] is True
    assert [f["code"] for f in out["findings"]] == ["R10.unverified_snapshot"]
    assert out["result"]["proof_trace"] == []


def test_readiness_requires_files_even_for_a_complete_caller_snapshot(server: MCPServer) -> None:
    ingested = ingest_documents(
        folder_files(SYNTHETIC / "ALPHA" / "GEN-1", "GEN-1"),
        project_id="ALPHA",
        package_id="GEN-1",
        as_of=datetime(2026, 12, 7, 12, tzinfo=UTC),
        synthetic_data=True,
    )

    out = _verdict(server, ingested.result.records)

    assert out["status"] == "needs_human"
    assert out["confidence"] == 0.0
    assert "assess_package" in out["handoff"]["evidence_needed"]


def test_the_verdict_chains_into_drafts_and_the_calendar(
    server: MCPServer, records: PackageRecords
) -> None:
    verdict = _verdict(server, records)
    drafts = call(server, "draft_actions", {"envelopes": [verdict]})
    assert not drafts.is_error, drafts.content
    assert drafts.structured_content is not None
    assert drafts.structured_content["result"]["drafts"]
    calendar = call(server, "calendar_events", {"envelopes": [verdict]})
    assert not calendar.is_error, calendar.content


def test_a_project_without_a_policy_is_refused(server: MCPServer, records: PackageRecords) -> None:
    other = records.model_copy(update={"project_id": "OMEGA"})
    text = error_text(call(server, "check_release_readiness", _args(other)))
    assert "No release policy for project 'OMEGA'" in text


def test_records_under_a_differently_cased_project_id_are_refused(
    server: MCPServer, records: PackageRecords
) -> None:
    other = records.model_copy(update={"project_id": "alpha"})
    text = error_text(call(server, "check_release_readiness", _args(other)))
    assert "cannot be decided" in text
