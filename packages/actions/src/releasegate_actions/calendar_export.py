"""Write a release calendar from a file of envelopes (RG-203).

``python -m releasegate_actions.calendar_export IN.json --json OUT.json --ics OUT.ics``

The input has the same shape ``python -m releasegate_actions`` reads: one entry per
package, each with its envelopes. Every envelope of every package goes into one
calendar. The web app reads the JSON as its agenda snapshot and serves the ICS as a
feed to subscribe to (``just calendar-export``). Reading and writing local files is all
this command does.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from releasegate_actions.__main__ import EnvelopeFile
from releasegate_actions.calendar import calendar_events, to_ics
from releasegate_core.calendar import CalendarRequest, CalendarResult


def calendar_file(source: dict[str, Any]) -> CalendarResult:
    """The calendar of every envelope in an envelope file."""
    parsed = EnvelopeFile.model_validate(source)
    envelopes = [e for package in parsed.packages for e in package.envelopes]
    return calendar_events(CalendarRequest(envelopes=envelopes))


def _write(path: Path, text: str, *, newline: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline=newline) as handle:
        handle.write(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m releasegate_actions.calendar_export", description=__doc__
    )
    parser.add_argument("source", type=Path, help="JSON file of envelopes per package")
    parser.add_argument("--json", type=Path, dest="json_out", help="where to write the events")
    parser.add_argument("--ics", type=Path, dest="ics_out", help="where to write the .ics feed")
    args = parser.parse_args(argv)
    try:
        result = calendar_file(json.loads(args.source.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        print(f"cannot build a calendar from {args.source}: {error}", file=sys.stderr)
        return 1
    document = json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    if args.json_out is None and args.ics_out is None:
        sys.stdout.write(document)
    if args.json_out is not None:
        _write(args.json_out, document)
    if args.ics_out is not None:
        _write(args.ics_out, to_ics(result), newline="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
