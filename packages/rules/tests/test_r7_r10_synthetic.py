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

from releasegate_core.enums import Disposition, PackageType, Role, RuleId, RuleStatus
from releasegate_core.records import (
    Addendum,
    Delegation,
    PackageRecords,
    PoRevision,
    ReleaseAuthorization,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.checks import EarlyReleaseException, EvidenceComplete, NoLaterAddenda
from releasegate_rules.context import RuleContext
from releasegate_rules.registry import RuleRegistry
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace

from .conftest import cite
from .test_notes_synthetic import LABELS, SYNTHETIC, TYPES, g, matrix, policy_for

pymupdf = pytest.importorskip("pymupdf")

AS_OF = datetime.fromisoformat("2026-12-07T00:00:00+00:00")
_TOTAL = re.compile(
    r"(?:Order total|Total order value)\s*\n?\s*USD\s*(?P<amount>[\d,]+(?:\.\d{2})?)"
)
_SECTIONS = re.compile(r"\bsections?\s+(?P<first>\d+)\s*(?:-|to|through|and)\s*(?P<last>\d+)")
_DELEGATED = re.compile(r"my authority to (?P<scope>.+?) for ")


def scenario(project: str, tag: str) -> dict[str, Any]:
    data = json.loads((LABELS / f"{project}.json").read_text())
    return next(s for s in data["scenarios"] if s["package_tag"] == tag)


def package_type(tag: str) -> Any:
    match = re.match(r"[A-Z]+", tag)
    assert match is not None
    return TYPES[match.group()]


def pdf_text(path: str) -> str:
    return "\n".join(page.get_text() for page in pymupdf.open(SYNTHETIC / path))


def order_total(path: str, doc: str) -> Any:
    match = _TOTAL.search(pdf_text(path))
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
    releases: list[ReleaseAuthorization] = []
    delegations: list[Delegation] = []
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
                        disposition=g(
                            Disposition(facts["disposition"]),
                            facts.get("stamp_wording", facts["disposition"]),
                            doc,
                        )
                        if facts.get("disposition")
                        else None,
                        reviewer_name=g(facts["reviewer"], facts["reviewer"], doc),
                        stamp_date=g(
                            date.fromisoformat(facts["reviewed_on"]), facts["reviewed_on"], doc
                        ),
                    )
                )
        elif kind == "addendum":
            addenda.append(addendum_from(tag, doc, facts))
        elif kind == "early_release":
            releases.append(release_from(tag, doc, facts))
        elif kind == "delegation":
            delegations.append(delegation_from(document["path"], doc, facts))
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
        delegations=delegations,
        addenda=addenda,
        release_authorizations=releases,
    )


def release_from(tag: str, doc: str, facts: dict[str, str]) -> ReleaseAuthorization:
    """The release email: "authorized to release sections 1-2 of SWGR-D101 to manufacture,
    effective November 28, 2026 through January 11, 2027"."""
    scope = facts["scope"]
    numbered = _SECTIONS.search(scope)
    sent = datetime.fromisoformat(facts["sent"])
    return ReleaseAuthorization(
        doc_id=doc,
        package_tag=g(tag, facts["subject"], doc),
        signer_name=g(facts["sender"], facts["sender"], doc),
        signed_at=g(sent, facts["sent"], doc),
        scope_text=g(scope, scope, doc),
        sections=(
            list(range(int(numbered["first"]), int(numbered["last"]) + 1)) if numbered else None
        ),
        valid_from=g(date.fromisoformat(facts["start"]), facts["start"], doc),
        valid_until=g(date.fromisoformat(facts["end"]), facts["end"], doc),
    )


def delegation_from(path: str, doc: str, facts: dict[str, str]) -> Delegation:
    """The delegation letter. Its scope sentence ("my authority to authorize early or
    partial release for ...") names the delegated actions."""
    text = " ".join(pdf_text(path).split())
    found = _DELEGATED.search(text)
    assert found is not None
    limit = facts["max_value"]
    return Delegation(
        doc_id=doc,
        reference=g(facts["reference"], facts["reference"], doc),
        from_person=g(facts["delegator"], facts["delegator"], doc),
        to_person=g(facts["delegate"], facts["delegate"], doc),
        role=g(Role(facts["role"]), facts["role"], doc),
        start_date=g(date.fromisoformat(facts["valid_from"]), facts["valid_from"], doc),
        end_date=g(date.fromisoformat(facts["valid_to"]), facts["valid_to"], doc),
        package_types=[PackageType(t) for t in facts["package_types"].split(",")],
        value_limit=g(Decimal(limit), limit, doc),
        scope=g(found["scope"], found.group(0), doc),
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
    return RuleRegistry([NoLaterAddenda(), EarlyReleaseException(), EvidenceComplete()]).evaluate(
        context
    )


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


@pytest.mark.parametrize(
    ("project", "tag", "sections"),
    [
        # Adversarial case 6: partial early release by email from the owner's side.
        ("ALPHA", "SWGR-B", "1,2"),
        ("BETA", "UPS-B1", ""),
        ("DELTA", "SWGR-D101", "1,2"),
    ],
)
def test_valid_early_release_states_its_exact_scope(project: str, tag: str, sections: str) -> None:
    result = only(trace(project, tag), RuleId.R9)
    assert (result.status, result.code) == (RuleStatus.PASS, "R9.partial_release")
    assert result.inputs["sections"] == sections
    assert result.inputs["scope"] == scenario_release(project, tag)["scope"]


def test_delegate_outside_the_delegated_package_types_cannot_release() -> None:
    # Adversarial case 6 without a valid delegation: OWN-DEL-D108 covers switchgear and
    # switchboards only, and ATS-D108 is a transfer switch.
    result = only(trace("DELTA", "ATS-D108"), RuleId.R9)
    assert (result.status, result.code) == (RuleStatus.FAIL, "R9.signer_not_authorized")
    assert "OWN-DEL-D108" in result.detail
    assert result.handoff is not None
    assert result.handoff.role is Role.OWNER_REPRESENTATIVE


@pytest.mark.parametrize("tag", ["SWGR-A", "SWBD-1", "GEN-1"])
def test_packages_without_a_release_are_not_requested(tag: str) -> None:
    result = only(trace("ALPHA", tag), RuleId.R9)
    assert (result.status, result.code) == (RuleStatus.PASS, "R9.not_requested")


def scenario_release(project: str, tag: str) -> dict[str, str]:
    return next(
        d["facts"] for d in scenario(project, tag)["documents"] if d["doc_type"] == "early_release"
    )


DEV = [
    (project, scene["package_tag"])
    for project in ("ALPHA", "BETA", "DELTA")
    for scene in json.loads((LABELS / f"{project}.json").read_text())["scenarios"]
]
UNREADABLE_ONLY_COPY = ("DELTA", "GEN-D109")


@pytest.mark.parametrize(("project", "tag"), [d for d in DEV if d != UNREADABLE_ONLY_COPY])
def test_every_prerequisite_has_a_source_on_readable_dev_packages(project: str, tag: str) -> None:
    result = only(trace(project, tag), RuleId.R10)
    assert (result.status, result.code) == (RuleStatus.PASS, "R10.complete")
    assert len(result.evidence) >= 10


def test_package_whose_only_submittal_copy_is_unreadable_goes_to_a_person() -> None:
    # Adversarial case 10: the stamped Rev A return of GEN-D109 exists only as a badly
    # degraded scan. These records hold native copies only, so no submittal is on file.
    result = only(trace(*UNREADABLE_ONLY_COPY), RuleId.R10)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R10.submittal_missing")
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER
