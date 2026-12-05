"""POST /v1/calendar and /v1/calendar/ics: cited dates as JSON and as RFC 5545, no network."""

from __future__ import annotations

import hashlib
import socket
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from icalendar import Calendar  # pyright: ignore[reportMissingTypeStubs]

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id

AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


def cite(quote: str, doc_id: str, page: int = 1) -> Evidence:
    sha = hashlib.sha256(doc_id.encode()).hexdigest()
    return Evidence(doc_id=doc_id, sha256=sha, page=page, quote=quote)


def window(latest: str | None = "2026-12-16") -> dict[str, Any]:
    """Tool 7 on synthetic SWGR-A: a 38 to 44 week quote and a November 2027 ROS date."""
    envelope = Envelope(
        tool=ToolName.COMPUTE_RELEASE_WINDOW,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id="ALPHA",
        package_id="SWGR-A",
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=0.95,
        summary="Latest safe release is 16 December 2026.",
        findings=[
            Finding(
                rule="lead_time",
                status=RuleStatus.PASS,
                detail="38 to 44 calendar weeks after release.",
                evidence=[cite("38-44 calendar weeks after release", "quote-q-sg-2231")],
            )
        ],
        result={"latest_release": latest, "optimistic_release": "2027-01-27"},
    )
    return envelope.model_dump(mode="json")


def due_handoff() -> dict[str, Any]:
    handoff = Handoff(
        role=Role.ENGINEER_OF_RECORD,
        rule="R5",
        reason="PO Rev 3 raised the main bus to 4000 A after Rev B was approved at 3200 A.",
        evidence_needed="An approved resubmittal showing the 4000 A main bus.",
        due_date=date(2026, 12, 14),
    )
    envelope = Envelope(
        tool=ToolName.MATCH_CONFIGURATION,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id="ALPHA",
        package_id="SWGR-A",
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=1.0,
        summary="one mismatch",
        findings=[
            Finding(
                rule="configuration.main_bus_ampacity",
                status=RuleStatus.FAIL,
                detail="Main bus ampacity: PO Rev 3 = 4000 A; submittal Rev B = 3200 A",
                evidence=[cite("4000 A", "po-alpha-1001-r3", 2)],
            )
        ],
        handoff=handoff,
        handoffs=[handoff],
    )
    return envelope.model_dump(mode="json")


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a network call was attempted while building the calendar")


def test_the_calendar_lists_cited_dates_in_order(client: TestClient) -> None:
    response = client.post("/v1/calendar", json={"envelopes": [window(), due_handoff()]})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "ReleaseGate release dates: ALPHA (SYNTHETIC)"
    assert [(e["kind"], e["date"]) for e in body["events"]] == [
        ("handoff_due", "2026-12-14"),
        ("latest_release", "2026-12-16"),
        ("optimistic_release", "2027-01-27"),
    ]
    assert body["events"][0]["role"] == "engineer_of_record"
    assert body["events"][0]["citations"][0]["quote"] == "4000 A"
    assert body["synthetic_data"] is True


def test_a_window_without_a_date_is_skipped(client: TestClient) -> None:
    body = client.post("/v1/calendar", json={"envelopes": [window(latest=None)]}).json()
    assert [e["kind"] for e in body["events"]] == ["optimistic_release"]
    assert body["skipped"] == ["ALPHA/SWGR-A: the release window gives no latest safe release date"]


def test_the_ics_route_returns_a_calendar_that_parses(client: TestClient) -> None:
    response = client.post("/v1/calendar/ics", json={"envelopes": [window(), due_handoff()]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert "releasegate.ics" in response.headers["content-disposition"]
    calendar: Any = Calendar.from_ical(response.text)  # pyright: ignore[reportUnknownMemberType]
    events = list(calendar.walk("VEVENT"))
    assert len(events) == 3
    assert all(event.errors == [] for event in events)
    assert response.text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")


def test_the_calendar_opens_no_connection(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket.socket, "sendto", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
    for path in ("/v1/calendar", "/v1/calendar/ics"):
        assert client.post(path, json={"envelopes": [window()]}).status_code == 200


def test_an_empty_request_is_invalid_input(client: TestClient) -> None:
    for path in ("/v1/calendar", "/v1/calendar/ics"):
        assert client.post(path, json={"envelopes": []}).status_code == 422


def test_the_routes_are_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/v1/calendar"]
    assert "text/calendar" in paths["/v1/calendar/ics"]["post"]["responses"]["200"]["content"]
