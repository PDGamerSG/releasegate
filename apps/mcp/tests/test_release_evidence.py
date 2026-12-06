from datetime import UTC, datetime

from releasegate_core.enums import ToolName
from releasegate_core.ids import IdPrefix, new_id
from releasegate_mcp.server import build_server

from .conftest import call, error_text, make_settings
from .test_revision_comparison import snapshot


def test_packet_indexes_the_controlling_po_pdf_from_the_same_snapshot() -> None:
    server = build_server(make_settings(release_evidence_enabled=True))
    controlling = snapshot(server, datetime(2026, 10, 19, 23, 59, tzinfo=UTC))
    verdict = {
        **controlling,
        "tool": ToolName.CHECK_RELEASE_READINESS.value,
        "run_id": new_id(IdPrefix.RUN),
        "result": {},
    }
    result = call(
        server, "release_evidence_packet", {"verdict": verdict, "controlling_records": controlling}
    )
    assert not result.is_error
    assert result.structured_content is not None
    packet = result.structured_content
    revisions = packet["controlling_records"]["revisions"]
    assert revisions["controlling_po"]["value"] == "3"
    assert revisions["reviewed_submittal"] is None
    cited_hash = revisions["controlling_po"]["evidence"]["sha256"]
    (document,) = [item for item in packet["documents"] if item["sha256"] == cited_hash]
    assert any(
        reference["run_id"] == controlling["run_id"]
        and reference["field"] == "controlling_po"
        and reference["evidence"]["page"] == 1
        for reference in document["references"]
    )
    verdict["as_of"] = "2026-10-20T23:59:00Z"
    mismatch = call(
        server, "release_evidence_packet", {"verdict": verdict, "controlling_records": controlling}
    )
    assert "match the verdict's package and as_of time" in error_text(mismatch)
