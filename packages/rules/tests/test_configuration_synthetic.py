"""match_configuration over the synthetic dev projects, built from their label facts.

Only the dev split (eval/splits.yaml) is used here: calibration and held-out projects are
never used to debug rules. Records are built from the generator's labels, the values a
perfect extraction would read, so this checks the comparison logic, not extraction.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from releasegate_core.enums import PackageType
from releasegate_core.evidence import Evidence
from releasegate_core.records import (
    Grounded,
    PackageRecords,
    PoRevision,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.configuration import MatchOutcome, match_configuration
from releasegate_rules.controlling import resolve_controlling_records

from .conftest import make_policy

LABELS = Path(__file__).resolve().parents[3] / "data" / "labels"
DEV_PROJECTS = ("ALPHA", "BETA", "DELTA")
TYPES = {
    "SWGR": PackageType.SWITCHGEAR,
    "SWBD": PackageType.SWITCHBOARD,
    "XFMR": PackageType.TRANSFORMER,
    "GEN": PackageType.GENERATOR,
    "UPS": PackageType.UPS,
    "ATS": PackageType.ATS,
    "PDU": PackageType.PDU,
}


def g[T](value: T, quote: str, doc: str) -> Grounded[T]:
    sha = hashlib.sha256(doc.encode()).hexdigest()
    return Grounded[T](value=value, evidence=Evidence(doc_id=doc, sha256=sha, page=1, quote=quote))


def day(text: str) -> date:
    return date.fromisoformat(text)


def records_for(project: str, scenario: dict[str, Any]) -> PackageRecords:
    tag = scenario["package_tag"]
    match = re.match(r"[A-Z]+", tag)
    assert match is not None
    pos: list[PoRevision] = []
    subs: list[SubmittalRevision] = []
    stamps: list[Stamp] = []
    seen: set[tuple[str, str]] = set()
    for document in scenario["documents"]:
        kind, doc, facts = document["doc_type"], document["doc_id"], document["facts"]
        if (kind, doc) in seen or document.get("duplicate_of"):
            continue
        seen.add((kind, doc))
        values = {
            key.split(".", 1)[1]: g(text, text, doc)
            for key, text in facts.items()
            if key.startswith("attribute.")
        }
        if kind == "purchase_order":
            pos.append(
                PoRevision(
                    doc_id=doc,
                    po_number=g(facts["po_number"], facts["po_number"], doc),
                    revision=g(facts["revision"], facts["revision"], doc),
                    revision_date=g(day(facts["issued"]), facts["issued"], doc),
                    executed=g(bool(facts.get("signed_on")), "signature block", doc),
                    attributes=values,
                )
            )
        elif kind == "submittal":
            number = facts["submittal_number"]
            subs.append(
                SubmittalRevision(
                    doc_id=doc,
                    submittal_number=g(number, number, doc),
                    revision=g(facts["revision"], facts["revision"], doc),
                    revision_date=g(day(facts["issued"]), facts["issued"], doc),
                    attributes=values,
                )
            )
            if facts.get("stamp_revision") and facts.get("reviewed_on"):
                stamps.append(
                    Stamp(
                        doc_id=f"{doc}-stamp",
                        submittal_number=g(number, number, doc),
                        applies_to_revision=g(facts["stamp_revision"], "stamp", doc),
                        stamp_date=g(day(facts["reviewed_on"]), facts["reviewed_on"], doc),
                    )
                )
    return PackageRecords(
        project_id=project,
        package_id=tag,
        package_type=TYPES[match.group()],
        as_of=datetime(2026, 12, 7, tzinfo=UTC),
        synthetic_data=True,
        po_revisions=pos,
        submittal_revisions=subs,
        stamps=stamps,
    )


def scenarios() -> list[Any]:
    found: list[Any] = []
    for project in DEV_PROJECTS:
        data = json.loads((LABELS / f"{project}.json").read_text())
        found += [
            pytest.param(project, s, id=f"{project}-{s['package_tag']}") for s in data["scenarios"]
        ]
    return found


@pytest.mark.parametrize(("project", "scenario"), scenarios())
def test_dev_scenarios(project: str, scenario: dict[str, Any]) -> None:
    records = records_for(project, scenario)
    policy = make_policy(project_id=project)
    result = match_configuration(records, resolve_controlling_records(records, policy), policy)
    if 1 in scenario["cases"]:
        # Adversarial case 1: a release-critical PO change after approval.
        assert result.outcome is MatchOutcome.MISMATCH
        assert result.blocking_changes
    else:
        assert result.outcome is MatchOutcome.MATCH, [
            c.detail for c in result.critical_mismatches + result.critical_unresolved
        ]
        assert not result.blocking_changes
    if 2 in scenario["cases"] and 1 not in scenario["cases"]:
        # Adversarial case 2: only non-critical changes after approval, noted.
        assert result.changes_after_approval
        assert not any(c.release_critical for c in result.changes_after_approval)
