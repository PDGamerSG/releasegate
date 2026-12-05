"""Rules R7 to R10 over the synthetic dev projects, built from their label facts.

Only the dev split (eval/splits.yaml) is used here. Records come from the generator's
labels, the values a perfect extraction would read. Values the labels do not record are
read from the synthetic documents themselves: the authority matrix from its workbook,
the order total from the PO's PDF, and an addendum's package type from its "Applies to"
line, which prints the package tag and type.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from releasegate_core.enums import RuleId, RuleStatus
from releasegate_core.records import (
    Addendum,
    PackageRecords,
    PoRevision,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.checks import NoLaterAddenda
from releasegate_rules.context import RuleContext
from releasegate_rules.registry import RuleRegistry
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace

from .conftest import cite
from .test_notes_synthetic import LABELS, SYNTHETIC, TYPES, g, matrix, policy_for

pymupdf = pytest.importorskip("pymupdf")

AS_OF = datetime.fromisoformat("2026-12-07T00:00:00+00:00")
_TOTAL = re.compile(r"Order total\s*\n?\s*USD\s*(?P<amount>[\d,]+(?:\.\d{2})?)")


def scenario(project: str, tag: str) -> dict[str, Any]:
    data = json.loads((LABELS / f"{project}.json").read_text())
    return next(s for s in data["scenarios"] if s["package_tag"] == tag)


def package_type(tag: str) -> Any:
    match = re.match(r"[A-Z]+", tag)
    assert match is not None
    return TYPES[match.group()]


def order_total(path: str, doc: str) -> Any:
    text = "\n".join(page.get_text() for page in pymupdf.open(SYNTHETIC / path))
    match = _TOTAL.search(text)
    if match is None:
        return None
    printed = match.group("amount")
    return g(Decimal(printed.replace(",", "")), f"USD {printed}", doc)


def attributes(doc: str, facts: dict[str, str]) -> dict[str, Any]:
    return {
        key.split(".", 1)[1]: g(text, text, doc)
        for key, text in facts.items()
        if key.startswith("attribute.")
    }


def records_for(project: str, tag: str, *extra: Addendum) -> PackageRecords:
    """The package's records as of the dev projects' as-of date, plus project addenda."""
    pos: list[PoRevision] = []
    subs: list[SubmittalRevision] = []
    stamps: list[Stamp] = []
    addenda: list[Addendum] = list(extra)
    for document in scenario(project, tag)["documents"]:
        kind, doc, facts = document["doc_type"], document["doc_id"], document["facts"]
        if document.get("duplicate_of") or document["copy_kind"] != "native":
            continue
        if kind == "purchase_order":
            pos.append(
                PoRevision(
                    doc_id=doc,
                    po_number=g(facts["po_number"], facts["po_number"], doc),
                    revision=g(facts["revision"], facts["revision"], doc),
                    revision_date=g(date.fromisoformat(facts["issued"]), facts["issued"], doc),
                    executed=g(bool(facts.get("signed_on")), "signature block", doc),
                    total_value=order_total(document["path"], doc),
                    attributes=attributes(doc, facts),
                )
            )
        elif kind == "submittal":
            number = facts["submittal_number"]
            subs.append(
                SubmittalRevision(
                    doc_id=doc,
                    submittal_number=g(number, number, doc),
                    revision=g(facts["revision"], facts["revision"], doc),
                    revision_date=g(date.fromisoformat(facts["issued"]), facts["issued"], doc),
                    attributes=attributes(doc, facts),
                )
            )
            if facts.get("stamp_revision") and facts.get("reviewed_on"):
                stamps.append(
                    Stamp(
                        doc_id=f"{doc}-stamp",
                        submittal_number=g(number, number, doc),
                        applies_to_revision=g(facts["stamp_revision"], "stamp", doc),
                        reviewer_name=g(facts["reviewer"], facts["reviewer"], doc),
                        stamp_date=g(
                            date.fromisoformat(facts["reviewed_on"]), facts["reviewed_on"], doc
                        ),
                    )
                )
        elif kind == "addendum":
            addenda.append(addendum_from(tag, doc, facts))
    return PackageRecords(
        project_id=project,
        package_id=tag,
        package_type=package_type(tag),
        as_of=AS_OF,
        synthetic_data=True,
        po_revisions=pos,
        submittal_revisions=subs,
        stamps=stamps,
        authority_entries=matrix(project),
        addenda=addenda,
    )


def addendum_from(tag: str, doc: str, facts: dict[str, str]) -> Addendum:
    kind = package_type(tag)
    applies = f"Applies to: {tag} ({kind.value})"
    return Addendum(
        doc_id=doc,
        number=g(facts["number"], f"ADDENDUM NO. {facts['number']}", doc),
        issue_date=g(date.fromisoformat(facts["issued"]), facts["issued"], doc),
        affected_package_types=[kind],
        affected_evidence=cite(applies, doc_id=doc),
        changes=attributes(doc, facts),
    )


def project_addenda(project: str, tag: str) -> list[Addendum]:
    """Addenda issued in another package's scenario: project-wide records."""
    return [
        addendum_from(tag, d["doc_id"], d["facts"])
        for d in scenario(project, tag)["documents"]
        if d["doc_type"] == "addendum"
    ]


def trace(project: str, tag: str, *extra: Addendum) -> ProofTrace:
    context = RuleContext(records=records_for(project, tag, *extra), policy=policy_for(project))
    return RuleRegistry([NoLaterAddenda()]).evaluate(context)


def only(found: ProofTrace, rule: RuleId) -> RuleResult:
    (result,) = found.entry(rule).results
    return result


@pytest.mark.parametrize(
    ("project", "tag", "approved", "issued"),
    [
        # Adversarial case 7: addendum 2 raises the kAIC requirement after approval.
        ("DELTA", "SWBD-D113", "2026-07-08", "2026-08-27"),
        ("BETA", "XFMR-B1", "2026-08-03", "2026-10-05"),
    ],
)
def test_addendum_after_approval_blocks(project: str, tag: str, approved: str, issued: str) -> None:
    result = only(trace(project, tag), RuleId.R7)
    assert (result.status, result.code) == (RuleStatus.FAIL, "R7.addendum_after_approval")
    assert result.inputs["approval_date"] == approved
    assert issued in [e.quote for e in result.evidence]
    assert result.handoff is not None


def test_switchboard_addendum_does_not_touch_delta_switchgear() -> None:
    switchboard = project_addenda("DELTA", "SWBD-D113")
    result = only(trace("DELTA", "SWGR-D107", *switchboard), RuleId.R7)
    assert (result.status, result.code) == (RuleStatus.PASS, "R7.no_later_addenda")
    assert "switchboard packages, not switchgear" in result.detail
