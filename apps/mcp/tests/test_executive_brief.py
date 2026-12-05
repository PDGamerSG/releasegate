"""The same executive brief is available as a read-only MCP view."""

from releasegate_mcp.server import build_server

from .conftest import call, make_settings
from .test_calendar import envelopes


def test_reports_handoff_and_unknown_release_date_from_existing_runs() -> None:
    server = build_server(make_settings(executive_brief_enabled=True))
    source = envelopes()
    result = call(server, "executive_brief", {"envelopes": source})
    assert not result.is_error
    assert result.structured_content is not None
    (row,) = result.structured_content["packages"]
    assert row["run_id"] == source[0]["run_id"]
    assert row["status"] == "needs_human"
    assert row["handoffs"][0]["role"] == "supplier"
    assert row["findings"][0]["evidence"][0]["quote"] == "Delivery: Approximately 30 to 36 weeks"
    assert row["window"] is None
