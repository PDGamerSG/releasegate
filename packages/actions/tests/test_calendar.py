"""Release calendar: hand-off due dates and release dates, cited, as JSON and as RFC 5545 ICS.

Every ICS output is parsed back with ``icalendar``, a separate implementation, and each
event must parse with no errors.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest
from icalendar import Calendar  # pyright: ignore[reportMissingTypeStubs]

from releasegate_actions.calendar import calendar_events, escape_text, fold_line, to_ics
from releasegate_core.calendar import CalendarEventKind, CalendarRequest, CalendarResult
from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Finding, Handoff

from .conftest import MISMATCH, MISMATCH_HANDOFF, cite, envelope

pytestmark = pytest.mark.usefixtures("no_network")

AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
DASH = "\u2013"
"""An en dash, as the synthetic quotes print it: three octets in UTF-8."""
WINDOW_FINDINGS = [
    Finding(
        rule="lead_time",
        status=RuleStatus.PASS,
        detail="38 to 44 calendar weeks after release to manufacture.",
        evidence=[cite("38-44 calendar weeks after release to manufacture", "quote-q-sg-2231")],
    ),
    Finding(
        rule="transit",
        status=RuleStatus.PASS,
        detail="12 calendar days, from the quote.",
        evidence=[cite("12 calendar days", "quote-q-sg-2231")],
    ),
    Finding(
        rule="ros",
        status=RuleStatus.PASS,
        detail="Required on site 15 November 2027.",
        evidence=[cite("Required on site 2027-11-15", "po-alpha-1001-r3")],
    ),
]
SUPPLIER_HANDOFF = Handoff(
    role=Role.SUPPLIER,
    rule="R10",
    reason="Quote Q-7731 does not state the lead-time clock basis, week type or transit time.",
    evidence_needed="A written quote revision that states what starts the 30 to 36 week clock.",
    question=f"Does the 30{DASH}36 week lead time start at purchase order, or at release?",
    due_date=date(2026, 12, 9),
)


def at(env: Envelope, **changes: Any) -> Envelope:
    return env.model_copy(update={"as_of": AS_OF, **changes})


def window(
    latest: object = "2026-12-16",
    optimistic: object = "2027-01-27",
    *,
    package: str = "SWGR-A",
    status: EnvelopeStatus = EnvelopeStatus.OK,
    handoff: Handoff | None = None,
) -> Envelope:
    handoffs = [handoff] if handoff else []
    env = envelope(
        ToolName.COMPUTE_RELEASE_WINDOW, status, WINDOW_FINDINGS, handoffs, package=package
    )
    return at(env, result={"latest_release": latest, "optimistic_release": optimistic})


def readiness_waiting_on_supplier() -> Envelope:
    finding = Finding(
        rule="R10",
        status=RuleStatus.UNRESOLVED,
        detail="The quote gives 30 to 36 weeks with no clock basis.",
        evidence=[cite(f"Delivery: Approximately 30{DASH}36 weeks", "quote-q-7731")],
    )
    env = envelope(
        ToolName.CHECK_RELEASE_READINESS,
        EnvelopeStatus.NEEDS_HUMAN,
        [finding],
        [SUPPLIER_HANDOFF],
        package="XFMR-2",
    )
    return at(env)


def configuration_due(due: date = date(2026, 12, 14)) -> Envelope:
    handoff = MISMATCH_HANDOFF.model_copy(update={"due_date": due})
    env = envelope(
        ToolName.MATCH_CONFIGURATION, EnvelopeStatus.OK, [MISMATCH], [handoff], package="SWGR-A"
    )
    return at(env)


def run(*envelopes: Envelope) -> CalendarResult:
    return calendar_events(CalendarRequest(envelopes=list(envelopes)))


def parsed_events(ics: str) -> list[Any]:
    calendar: Any = Calendar.from_ical(ics)  # pyright: ignore[reportUnknownMemberType]
    events = list(calendar.walk("VEVENT"))
    for event in events:
        assert event.errors == [], event.errors
    return events


def test_a_window_gives_its_latest_and_optimistic_release_dates() -> None:
    result = run(window())
    kinds = [(e.kind, e.date) for e in result.events]
    assert kinds == [
        (CalendarEventKind.LATEST_RELEASE, date(2026, 12, 16)),
        (CalendarEventKind.OPTIMISTIC_RELEASE, date(2027, 1, 27)),
    ]
    latest = result.events[0]
    assert latest.role is None
    assert "Latest safe release date for ALPHA/SWGR-A: 2026-12-16." in latest.description
    assert "9 days left as of 2026-12-07" in latest.description
    assert {c.quote for c in latest.citations} == {
        "38-44 calendar weeks after release to manufacture",
        "12 calendar days",
        "Required on site 2027-11-15",
    }
    assert latest.sources[0].tool is ToolName.COMPUTE_RELEASE_WINDOW


def test_a_closed_window_stays_and_says_how_long_ago_it_closed() -> None:
    result = run(window("2026-12-01", "2027-01-12", package="UPS-1"))
    latest = result.events[0]
    assert latest.date == date(2026, 12, 1)
    assert "Closed: this date passed 6 days before 2026-12-07." in latest.description


def test_a_window_closing_today_says_so() -> None:
    assert "Closes today, 2026-12-07." in run(window("2026-12-07")).events[0].description


def test_a_needs_human_window_gives_no_date_and_is_listed_as_skipped() -> None:
    result = run(
        window(
            None,
            None,
            package="XFMR-2",
            status=EnvelopeStatus.NEEDS_HUMAN,
            handoff=SUPPLIER_HANDOFF,
        )
    )
    assert [e.kind for e in result.events] == [CalendarEventKind.HANDOFF_DUE]
    assert result.skipped == [
        "ALPHA/XFMR-2: the release window is needs_human, so it gives no date"
    ]


@pytest.mark.parametrize(
    "value", [None, "", "16 December 2026", "2026-13-01", 20261216, "2026-12-16T00:00"]
)
def test_a_window_date_that_is_not_an_iso_date_is_skipped(value: object) -> None:
    result = run(window(value, "2027-01-27"))
    assert [e.kind for e in result.events] == [CalendarEventKind.OPTIMISTIC_RELEASE]
    assert result.skipped == ["ALPHA/SWGR-A: the release window gives no latest safe release date"]


def test_identical_handoffs_merge_into_one_event_with_every_source() -> None:
    readiness = readiness_waiting_on_supplier()
    win = window(
        None, None, package="XFMR-2", status=EnvelopeStatus.NEEDS_HUMAN, handoff=SUPPLIER_HANDOFF
    )
    result = run(readiness, win)
    handoffs = [e for e in result.events if e.kind is CalendarEventKind.HANDOFF_DUE]
    assert len(handoffs) == 1
    event = handoffs[0]
    assert event.role is Role.SUPPLIER
    assert event.date == date(2026, 12, 9)
    assert [s.run_id for s in event.sources] == [readiness.run_id, win.run_id]
    assert event.title == "XFMR-2: supplier to act (R10)"
    assert f"Question: Does the 30{DASH}36 week lead time start" in event.description


def test_a_handoff_cites_the_open_findings_of_its_rule() -> None:
    event = run(configuration_due()).events[0]
    assert event.kind is CalendarEventKind.HANDOFF_DUE
    assert [c.quote for c in event.citations] == ["4000 A", "3200 A"]
    assert event.role is Role.ENGINEER_OF_RECORD


def test_a_handoff_without_a_due_date_gives_no_event() -> None:
    env = at(
        envelope(ToolName.MATCH_CONFIGURATION, EnvelopeStatus.OK, [MISMATCH], [MISMATCH_HANDOFF])
    )
    assert run(env).events == []


def test_the_uid_stays_the_same_when_a_date_moves() -> None:
    first = run(configuration_due(date(2026, 12, 14)), window("2026-12-16")).events
    moved = run(configuration_due(date(2026, 12, 18)), window("2026-12-19")).events
    assert {e.kind: e.uid for e in first} == {e.kind: e.uid for e in moved}
    assert {e.kind: e.date for e in first} != {e.kind: e.date for e in moved}


def test_two_due_dates_for_one_handoff_keep_the_earliest() -> None:
    result = run(configuration_due(date(2026, 12, 18)), configuration_due(date(2026, 12, 14)))
    (event,) = result.events
    assert event.date == date(2026, 12, 14)
    assert "Later due dates given for the same hand-off: 2026-12-18." in event.description


def test_events_are_in_date_order_and_the_name_marks_synthetic_data() -> None:
    result = run(window(), configuration_due(), readiness_waiting_on_supplier())
    assert [e.date for e in result.events] == sorted(e.date for e in result.events)
    assert result.name == "ReleaseGate release dates: ALPHA (SYNTHETIC)"
    assert all(e.description.startswith("SYNTHETIC DATA.\n") for e in result.events)


def test_real_data_carries_no_synthetic_mark() -> None:
    env = window().model_copy(update={"synthetic_data": False})
    result = run(env)
    assert result.name == "ReleaseGate release dates: ALPHA"
    assert not result.events[0].description.startswith("SYNTHETIC")


def test_the_description_lists_each_source_and_citation() -> None:
    event = run(configuration_due()).events[0]
    sha = event.citations[0].sha256
    assert sha is not None
    assert (
        f"- run {event.sources[0].run_id}, tool match_configuration, rule R5" in event.description
    )
    assert f'[1] po-alpha-1001-r3, page 2: "4000 A" (sha256 {sha[:12]})' in event.description


def test_the_ics_parses_with_no_errors_and_keeps_every_event() -> None:
    result = run(window(), configuration_due(), readiness_waiting_on_supplier())
    ics = to_ics(result)
    events = parsed_events(ics)
    assert len(events) == len(result.events)
    for parsed, event in zip(events, result.events, strict=True):
        assert str(parsed["UID"]) == event.uid
        assert parsed.decoded("DTSTART") == event.date
        assert (parsed.decoded("DTEND") - event.date).days == 1
        assert str(parsed["SUMMARY"]) == event.title
        assert str(parsed["DESCRIPTION"]) == event.description


def test_the_ics_calendar_properties() -> None:
    ics = to_ics(run(window()))
    calendar: Any = Calendar.from_ical(ics)  # pyright: ignore[reportUnknownMemberType]
    assert str(calendar["VERSION"]) == "2.0"
    assert str(calendar["PRODID"]) == "-//ReleaseGate//Release calendar//EN"
    assert str(calendar["CALSCALE"]) == "GREGORIAN"
    assert str(calendar["METHOD"]) == "PUBLISH"
    assert str(calendar["X-WR-CALNAME"]) == "ReleaseGate release dates: ALPHA (SYNTHETIC)"
    assert "DTSTAMP:20261207T033000Z\r\n" in ics


def test_the_ics_uses_crlf_and_no_line_exceeds_75_octets() -> None:
    ics = to_ics(run(window(), configuration_due(), readiness_waiting_on_supplier()))
    assert ics.endswith("END:VCALENDAR\r\n")
    lines = ics.split("\r\n")[:-1]
    assert all("\n" not in line and "\r" not in line for line in lines)
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)


def test_the_ics_is_deterministic() -> None:
    envelopes = [window(), configuration_due()]
    assert to_ics(run(*envelopes)) == to_ics(run(*envelopes))


def test_folding_never_splits_a_utf8_character() -> None:
    line = "DESCRIPTION:" + f"30{DASH}36 weeks \u00e9 " * 20
    folded = fold_line(line)
    parts = folded.split("\r\n ")
    assert len(parts) > 1
    assert all(len(p.encode("utf-8")) <= 75 - (i > 0) for i, p in enumerate(parts))
    assert "".join(parts) == line


def test_a_short_line_is_not_folded() -> None:
    assert fold_line("VERSION:2.0") == "VERSION:2.0"


def test_escaping_covers_backslash_semicolon_comma_and_line_breaks() -> None:
    assert escape_text("a\\b;c,d\ne\r\nf") == r"a\\b\;c\,d\ne\nf"


def test_escaped_text_round_trips_through_a_parser() -> None:
    title = "Rev C; 4000 A, main bus \\ breaker"
    env = configuration_due()
    result = run(env)
    event = result.events[0].model_copy(update={"title": title})
    ics = to_ics(result.model_copy(update={"events": [event]}))
    (parsed,) = parsed_events(ics)
    assert str(parsed["SUMMARY"]) == title


def test_a_handoff_whose_rule_passes_cites_that_rule() -> None:
    passing = Finding(
        rule="R3",
        status=RuleStatus.PASS,
        detail="Passes for sections 1 and 2 only.",
        evidence=[cite("[X] REVISE AND RESUBMIT", "sub-262300-004-ra")],
    )
    handoff = Handoff(
        role=Role.ENGINEER_OF_RECORD,
        rule="R3",
        reason="Rev B is still under review, so sections 3 to 5 stay on hold.",
        evidence_needed="A disposition on Rev B that covers sections 3 to 5.",
        due_date=date(2026, 12, 8),
    )
    env = at(envelope(ToolName.MATCH_CONFIGURATION, EnvelopeStatus.OK, [passing], [handoff]))
    (event,) = run(env).events
    assert [c.quote for c in event.citations] == ["[X] REVISE AND RESUBMIT"]


def test_a_handoff_with_nothing_to_cite_says_so() -> None:
    handoff = Handoff(
        role=Role.BUYER,
        reason="The conservative release window closed on 1 December 2026.",
        evidence_needed="Written confirmation of a 50-week production slot.",
        due_date=date(2026, 12, 7),
    )
    env = at(envelope(ToolName.MATCH_CONFIGURATION, EnvelopeStatus.OK, [], [handoff]))
    (event,) = run(env).events
    assert event.citations == []
    assert event.description.endswith("Evidence: none attached in the source run.")
