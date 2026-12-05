"""calendar_events over MCP: cited due dates and release dates, read-only and offline."""

from __future__ import annotations

import hashlib
import socket
from datetime import UTC, date, datetime
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.calendar import CalendarResult
from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_mcp.server import build_server

from .conftest import call, make_settings

AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
QUOTE = Evidence(
    doc_id="quote-q-7731",
    sha256=hashlib.sha256(b"quote-q-7731").hexdigest(),
    page=1,
    quote="Delivery: Approximately 30 to 36 weeks",
)
SUPPLIER = Handoff(
    role=Role.SUPPLIER,
    rule="R10",
    reason="Quote Q-7731 does not state what starts the lead-time clock.",
    evidence_needed="A quote revision that states the clock basis and week type.",
    due_date=date(2026, 12, 9),
)


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def xfmr2(tool: ToolName, status: EnvelopeStatus, result: dict[str, Any]) -> dict[str, Any]:
    """Synthetic XFMR-2: readiness and window both wait on the same supplier answer."""
    finding_rule = "R10" if tool is ToolName.CHECK_RELEASE_READINESS else "lead_time"
    envelope = Envelope(
        tool=tool,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id="ALPHA",
        package_id="XFMR-2",
        synthetic_data=True,
        status=status,
        confidence=0.4,
        summary="Waiting on the supplier's clock basis.",
        findings=[
            Finding(
                rule=finding_rule,
                status=RuleStatus.UNRESOLVED,
                detail="No clock basis.",
                evidence=[QUOTE],
            )
        ],
        handoff=SUPPLIER,
        handoffs=[SUPPLIER],
        result=result,
    )
    return envelope.model_dump(mode="json")


def envelopes() -> list[dict[str, Any]]:
    return [
        xfmr2(ToolName.CHECK_RELEASE_READINESS, EnvelopeStatus.NEEDS_HUMAN, {}),
        xfmr2(
            ToolName.COMPUTE_RELEASE_WINDOW,
            EnvelopeStatus.NEEDS_HUMAN,
            {"latest_release": None, "optimistic_release": None},
        ),
    ]


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a network call was attempted while building the calendar")


def test_one_supplier_handoff_from_two_results_is_one_event(server: MCPServer) -> None:
    result = call(server, "calendar_events", {"envelopes": envelopes()})
    assert not result.is_error
    assert result.structured_content is not None
    calendar = CalendarResult.model_validate(result.structured_content)
    (event,) = calendar.events
    assert event.role is Role.SUPPLIER
    assert event.date == date(2026, 12, 9)
    assert len(event.sources) == 2
    assert event.citations == [QUOTE]
    assert calendar.skipped == [
        "ALPHA/XFMR-2: the release window is needs_human, so it gives no date"
    ]


def test_the_calendar_over_mcp_opens_no_connection(
    server: MCPServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket.socket, "sendto", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
    assert not call(server, "calendar_events", {"envelopes": envelopes()}).is_error


def test_an_empty_request_is_refused(server: MCPServer) -> None:
    assert call(server, "calendar_events", {"envelopes": []}).is_error
