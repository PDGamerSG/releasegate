from datetime import UTC, datetime
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_mcp.server import build_server

from .conftest import call, error_text, make_settings, swgr_a_records


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings(revision_comparison_enabled=True))


def snapshot(server: MCPServer, as_of: datetime) -> dict[str, Any]:
    records = swgr_a_records().model_copy(update={"as_of": as_of})
    result = call(
        server, "resolve_controlling_records", {"records": records.model_dump(mode="json")}
    )
    assert not result.is_error
    assert result.structured_content is not None
    return result.structured_content


def test_changed_po_and_bus_rating_cite_both_pdfs(server: MCPServer) -> None:
    before = snapshot(server, datetime(2026, 8, 10, 23, 59, tzinfo=UTC))
    after = snapshot(server, datetime(2026, 10, 19, 23, 59, tzinfo=UTC))
    result = call(server, "compare_revisions", {"snapshots": [after, before]})
    assert not result.is_error
    assert result.structured_content is not None
    comparison = result.structured_content
    assert comparison["before"]["run_id"] == before["run_id"]
    assert comparison["after"]["run_id"] == after["run_id"]
    changes = {change["field"]: change for change in comparison["changes"]}
    po = changes["controlling_po"]
    amps = changes["controlling_po.main_bus_ampacity"]
    assert po["status"] == amps["status"] == "changed"
    assert (po["before"]["value"], po["after"]["value"]) == ("2", "3")
    assert (amps["before"]["value"], amps["after"]["value"]) == ("3200 A", "4000 A")
    for key, quote in (("before", "3200 A"), ("after", "4000 A")):
        assert amps[key]["evidence"]["quote"] == quote
        assert amps[key]["evidence"]["page"] == 1
        assert amps[key]["evidence"]["sha256"] == po[key]["evidence"]["sha256"]
    assert amps["before"]["evidence"]["sha256"] != amps["after"]["evidence"]["sha256"]
    assert changes["reviewed_submittal"]["status"] == "unknown"
    assert comparison["after"]["status"] == "needs_human"
    assert comparison["after"]["handoffs"][0]["role"] == "document_controller"


def test_rerunning_with_the_same_document_hash_does_not_change_the_po(server: MCPServer) -> None:
    snapshots = [snapshot(server, datetime(2026, 10, day, 23, 59, tzinfo=UTC)) for day in (19, 20)]
    result = call(server, "compare_revisions", {"snapshots": snapshots})
    assert not result.is_error
    assert result.structured_content is not None
    assert all(item["status"] == "unknown" for item in result.structured_content["changes"])


def test_ambiguous_po_does_not_look_like_a_revision_change(server: MCPServer) -> None:
    older = snapshot(server, datetime(2026, 8, 10, 23, 59, tzinfo=UTC))
    records = swgr_a_records()
    latest = records.po_revisions[-1].model_copy(update={"executed": None})
    records = records.model_copy(update={"po_revisions": [*records.po_revisions[:-1], latest]})
    result = call(
        server, "resolve_controlling_records", {"records": records.model_dump(mode="json")}
    )
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["result"]["po"]["status"] == "ambiguous"

    diff = call(server, "compare_revisions", {"snapshots": [older, result.structured_content]})
    assert not diff.is_error
    assert diff.structured_content is not None
    changes = {change["field"]: change for change in diff.structured_content["changes"]}
    assert changes["controlling_po"]["status"] == "unknown"
    assert changes["controlling_po"]["before"]["value"] == "2"
    assert changes["controlling_po"]["after"] is None
    assert diff.structured_content["after"]["handoffs"][0]["rule"] == "R1"


def test_different_packages_cannot_be_compared(server: MCPServer) -> None:
    older = snapshot(server, datetime(2026, 8, 10, 23, 59, tzinfo=UTC))
    newer = snapshot(server, datetime(2026, 10, 19, 23, 59, tzinfo=UTC))
    newer["package_id"] = "SWGR-B"
    newer["result"]["package_id"] = "SWGR-B"
    result = call(server, "compare_revisions", {"snapshots": [older, newer]})
    assert "same project and package" in error_text(result)
