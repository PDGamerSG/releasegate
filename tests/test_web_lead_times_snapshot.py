"""The web app's lead-time snapshot meets the lead-time contract.

``apps/web/src/preview/lead-times.json`` is written by ``just lead-times-export``. The
page at ``/lead-times`` shows it as it is, so it must parse as a
:class:`LeadTimeResult`, be labeled synthetic, cite only files of the synthetic projects
by their sha256, and give no point that its own citation does not print.
"""

from __future__ import annotations

import hashlib
import re
from functools import cache
from pathlib import Path

from releasegate_core.evidence import Evidence
from releasegate_core.lead_time import (
    LeadTimeRange,
    LeadTimeResult,
    LeadTimeStatus,
    QuotedLeadTime,
)

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "apps" / "web" / "src" / "preview" / "lead-times.json"
CORPUS = ROOT / "data" / "synthetic"


@cache
def _result() -> LeadTimeResult:
    return LeadTimeResult.model_validate_json(SNAPSHOT.read_text(encoding="utf-8"))


@cache
def _project_of_file() -> dict[str, str]:
    """The sha256 of every file under a synthetic project folder, and that project."""
    return {
        hashlib.sha256(path.read_bytes()).hexdigest(): project.name
        for project in CORPUS.iterdir()
        if project.is_dir()
        for path in project.rglob("*")
        if path.is_file()
    }


def _given() -> list[LeadTimeRange]:
    return [r for r in _result().ranges if r.status is LeadTimeStatus.OK]


def _quotes() -> list[QuotedLeadTime]:
    result = _result()
    quotes = [q for r in result.ranges for q in r.quotes]
    if result.comparison is not None and result.comparison.quoted is not None:
        quotes.append(result.comparison.quoted)
    return quotes


def _numbers(evidence: Evidence) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", evidence.quote))


def test_the_snapshot_is_a_synthetic_lead_time_result_with_ranges() -> None:
    result = _result()
    assert result.synthetic_data is True
    assert _given()
    assert any(r.status is LeadTimeStatus.NEEDS_HUMAN for r in result.ranges)
    assert all(r.handoff is not None for r in result.ranges if r.status is not LeadTimeStatus.OK)


def test_every_citation_is_a_file_of_the_project_it_names() -> None:
    files = _project_of_file()
    for quote in _quotes():
        for evidence in quote.evidence:
            assert evidence.sha256 is not None
            assert files.get(evidence.sha256) == quote.project_id, quote.doc_id
    for skipped in _result().skipped:
        for evidence in skipped.evidence:
            assert evidence.sha256 is not None
            assert files.get(evidence.sha256) == skipped.project_id, skipped.package_id


def test_every_point_is_a_number_its_citation_prints() -> None:
    files = _project_of_file()
    for found in _given():
        stated = {(q.project_id, q.package_id): (q.min_weeks, q.max_weeks) for q in found.quotes}
        low, high = found.typical_low, found.typical_high
        for point in (found.shortest, low, high, found.plan_for, found.longest):
            assert point is not None
            assert point.weeks in stated[(point.project_id, point.package_id)]
            assert format(point.weeks.normalize(), "f") in _numbers(point.evidence)
            assert point.evidence.sha256 is not None
            assert files.get(point.evidence.sha256) == point.project_id


def test_the_compared_quote_is_left_out_of_the_ranges() -> None:
    comparison = _result().comparison
    assert comparison is not None
    assert comparison.quoted is not None
    pooled = {(q.project_id, q.package_id) for r in _result().ranges for q in r.quotes}
    assert (comparison.project_id, comparison.package_id) not in pooled
    assert comparison.past_quotes_longer <= comparison.past_quotes
