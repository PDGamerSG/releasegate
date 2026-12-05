"""python -m releasegate_actions.calendar_export: one calendar from every package of a file."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from icalendar import Calendar  # pyright: ignore[reportMissingTypeStubs]

from releasegate_actions.calendar_export import main
from releasegate_core.calendar import CalendarResult
from releasegate_core.enums import EnvelopeStatus, ToolName
from releasegate_core.envelope import Envelope

from .conftest import MISMATCH, MISMATCH_HANDOFF, envelope


def due_mismatch() -> Envelope:
    handoff = MISMATCH_HANDOFF.model_copy(update={"due_date": date(2026, 12, 14)})
    return envelope(ToolName.MATCH_CONFIGURATION, EnvelopeStatus.OK, [MISMATCH], [handoff])


def window(package: str, latest: str) -> Envelope:
    env = envelope(ToolName.COMPUTE_RELEASE_WINDOW, EnvelopeStatus.OK, package=package)
    return env.model_copy(update={"result": {"latest_release": latest}})


def envelope_file(tmp_path: Path) -> Path:
    entries: list[dict[str, Any]] = [
        {
            "project_id": "ALPHA",
            "package_id": package,
            "envelopes": [e.model_dump(mode="json") for e in envelopes],
        }
        for package, envelopes in (
            ("SWGR-A", [due_mismatch(), window("SWGR-A", "2026-12-16")]),
            ("UPS-1", [window("UPS-1", "2026-12-01")]),
        )
    ]
    path = tmp_path / "envelopes.json"
    path.write_text(json.dumps({"packages": entries}), encoding="utf-8")
    return path


def test_every_package_goes_into_one_calendar(tmp_path: Path) -> None:
    out_json = tmp_path / "out" / "calendar.json"
    out_ics = tmp_path / "out" / "alpha.ics"
    assert main([str(envelope_file(tmp_path)), "--json", str(out_json), "--ics", str(out_ics)]) == 0
    result = CalendarResult.model_validate_json(out_json.read_text(encoding="utf-8"))
    assert [(e.package_id, e.kind.value) for e in result.events] == [
        ("UPS-1", "latest_release"),
        ("SWGR-A", "handoff_due"),
        ("SWGR-A", "latest_release"),
    ]
    raw = out_ics.read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")
    calendar: Any = Calendar.from_ical(raw)  # pyright: ignore[reportUnknownMemberType]
    assert len(list(calendar.walk("VEVENT"))) == 3


def test_without_outputs_the_events_go_to_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(envelope_file(tmp_path))]) == 0
    assert json.loads(capsys.readouterr().out)["events"]


def test_a_broken_file_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"packages": []}', encoding="utf-8")
    assert main([str(bad)]) == 1
    assert "cannot build a calendar" in capsys.readouterr().err
