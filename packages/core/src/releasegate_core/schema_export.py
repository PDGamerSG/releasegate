"""Export the JSON Schemas of the public contract to ``packages/core/schemas/``.

Run ``python -m releasegate_core.schema_export`` after changing a public model, and
commit the result. ``--check`` exits non-zero when the committed files are stale, which
CI uses through the test suite.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import BaseModel

from releasegate_core.calendar import CalendarEvent, CalendarRequest, CalendarResult
from releasegate_core.drafts import Draft, DraftActionsResult, DraftRequest
from releasegate_core.envelope import SCHEMA_VERSION, Envelope, ModelUsage
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.executive_brief import ExecutiveBrief, ExecutiveBriefRequest
from releasegate_core.lead_time import LeadTimeRequest, LeadTimeResult
from releasegate_core.priority import PriorityRequest, PriorityResult
from releasegate_core.release_evidence import ReleaseEvidencePacket, ReleaseEvidenceRequest
from releasegate_core.release_window import ReleaseWindowRequest, ReleaseWindowResult
from releasegate_core.revision_comparison import RevisionComparison, RevisionComparisonRequest

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas" / SCHEMA_VERSION.replace("/", "-")
SCHEMA_BASE_URI = "https://github.com/PDGamerSG/releasegate/schemas/" + SCHEMA_VERSION

PUBLIC_MODELS: dict[str, type[BaseModel]] = {
    "calendar_event": CalendarEvent,
    "calendar_request": CalendarRequest,
    "calendar_result": CalendarResult,
    "draft": Draft,
    "draft_actions_result": DraftActionsResult,
    "draft_request": DraftRequest,
    "envelope": Envelope,
    "evidence": Evidence,
    "executive_brief": ExecutiveBrief,
    "executive_brief_request": ExecutiveBriefRequest,
    "finding": Finding,
    "handoff": Handoff,
    "lead_time_request": LeadTimeRequest,
    "lead_time_result": LeadTimeResult,
    "model_usage": ModelUsage,
    "priority_request": PriorityRequest,
    "priority_result": PriorityResult,
    "release_evidence_packet": ReleaseEvidencePacket,
    "release_evidence_request": ReleaseEvidenceRequest,
    "release_window_request": ReleaseWindowRequest,
    "release_window_result": ReleaseWindowResult,
    "revision_comparison": RevisionComparison,
    "revision_comparison_request": RevisionComparisonRequest,
}
"""File stem to model. Tool input and result models are added here as tools are built."""


def render_schemas() -> dict[str, str]:
    """Return ``{file name: JSON text}`` for every public model."""
    rendered: dict[str, str] = {}
    for stem, model in sorted(PUBLIC_MODELS.items()):
        schema = model.model_json_schema(by_alias=True, mode="serialization")
        document = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{SCHEMA_BASE_URI}/{stem}.schema.json",
            **schema,
        }
        rendered[f"{stem}.schema.json"] = json.dumps(document, indent=2, sort_keys=True) + "\n"
    return rendered


def stale_files(directory: Path = SCHEMA_DIR) -> list[str]:
    """Names of schema files that are missing, changed, or no longer generated."""
    expected = render_schemas()
    stale = [
        name
        for name, text in expected.items()
        if not (directory / name).is_file() or (directory / name).read_text() != text
    ]
    if directory.is_dir():
        stale += [p.name for p in directory.glob("*.schema.json") if p.name not in expected]
    return sorted(stale)


def write_schemas(directory: Path = SCHEMA_DIR) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    expected = render_schemas()
    for path in directory.glob("*.schema.json"):
        if path.name not in expected:
            path.unlink()
    for name, text in expected.items():
        (directory / name).write_text(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed schemas are stale")
    args = parser.parse_args(argv)
    if args.check:
        stale = stale_files()
        if stale:
            print("stale JSON Schemas: " + ", ".join(stale), file=sys.stderr)
            print("run: uv run python -m releasegate_core.schema_export", file=sys.stderr)
            return 1
        print("JSON Schemas are current")
        return 0
    write_schemas()
    print(f"wrote {len(PUBLIC_MODELS)} schemas to {SCHEMA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
