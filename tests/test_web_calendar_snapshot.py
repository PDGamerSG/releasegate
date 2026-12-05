"""The web app's release calendar snapshot and .ics feed still meet the calendar contract.

``just calendar-export`` writes ``apps/web/src/preview/calendar.json``, which the agenda
page reads, and ``apps/web/public/calendar/alpha.ics``, which the deployed site serves
as a feed to subscribe to. Both come from the same preview envelopes, so they must
agree, stay labelled synthetic, parse as RFC 5545, and show every citation's quote.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from icalendar import Calendar  # pyright: ignore[reportMissingTypeStubs]

from releasegate_actions.calendar import to_ics
from releasegate_core.calendar import CalendarEventKind, CalendarResult

WEB = Path(__file__).resolve().parents[1] / "apps" / "web"
SNAPSHOT = WEB / "src" / "preview" / "calendar.json"
FEED = WEB / "public" / "calendar" / "alpha.ics"


def _result() -> CalendarResult:
    return CalendarResult.model_validate_json(SNAPSHOT.read_text(encoding="utf-8"))


def test_the_snapshot_is_synthetic_and_labelled() -> None:
    result = _result()
    assert result.synthetic_data is True
    assert result.name.endswith("(SYNTHETIC)")
    assert all(e.synthetic_data for e in result.events)
    assert all(e.description.startswith("SYNTHETIC DATA.\n") for e in result.events)


def test_every_window_date_and_handoff_is_listed() -> None:
    result = _result()
    windows = {e.package_id for e in result.events if e.kind is CalendarEventKind.LATEST_RELEASE}
    assert windows == {"GEN-1", "SWBD-1", "SWGR-A", "SWGR-B", "UPS-1"}
    assert result.skipped == [
        "ALPHA/XFMR-2: the release window is needs_human, so it gives no date"
    ]
    handoffs = [e for e in result.events if e.kind is CalendarEventKind.HANDOFF_DUE]
    assert all(e.role is not None for e in handoffs)
    xfmr2 = [e for e in handoffs if e.package_id == "XFMR-2"]
    assert len(xfmr2) == 1
    assert len(xfmr2[0].sources) == 2


def test_events_are_in_date_order_and_quote_their_citations() -> None:
    events = _result().events
    assert [e.date for e in events] == sorted(e.date for e in events)
    for event in events:
        for citation in event.citations:
            assert f'"{citation.quote}"' in event.description


def test_the_feed_is_the_snapshot_written_as_ics() -> None:
    raw = FEED.read_bytes()
    assert raw.decode("utf-8") == to_ics(_result())


def test_the_feed_parses_with_no_errors() -> None:
    calendar: Any = Calendar.from_ical(FEED.read_bytes())  # pyright: ignore[reportUnknownMemberType]
    events = list(calendar.walk("VEVENT"))
    assert [str(e["UID"]) for e in events] == [e.uid for e in _result().events]
    assert all(e.errors == [] for e in events)
