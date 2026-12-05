"""Release rules R7 to R10 on synthetic records with cited inputs."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from releasegate_core.enums import EvidenceKind, PackageType, Role, RuleStatus
from releasegate_core.policy import Policy
from releasegate_core.records import Addendum, CommercialStatus, Grounded
from releasegate_rules.checks import CommercialPrerequisitesMet, NoLaterAddenda
from releasegate_rules.context import RuleContext
from releasegate_rules.registry import run_rule

from .conftest import cite, make_context, make_policy
from .test_controlling import D1, D2, D3, g, stamp, sub

SWGR = PackageType.SWITCHGEAR

# --- R7: later addenda ----------------------------------------------------------------


def addendum(
    label: str,
    day: date | None,
    *,
    types: list[PackageType] | None = None,
    changes: dict[str, str] | None = None,
) -> Addendum:
    doc = f"addendum-{label}"
    return Addendum(
        doc_id=doc,
        number=g(label, f"ADDENDUM NO. {label}", doc),
        issue_date=g(day, f"Issued {day.isoformat()}", doc) if day else None,
        affected_package_types=types or [],
        affected_evidence=(
            cite("Applies to: " + ", ".join(t.value for t in types), doc_id=doc) if types else None
        ),
        changes={key: g(text, text, doc) for key, text in (changes or {}).items()},
    )


def r7_context(*addenda: Addendum, policy: Policy | None = None, **records: Any) -> RuleContext:
    defaults: dict[str, Any] = {
        "submittal_revisions": [sub("B", D1)],
        "stamps": [stamp("B", D2)],
        "addenda": list(addenda),
    }
    return make_context(policy, **{**defaults, **records})


def r7(*addenda: Addendum, **records: Any) -> list[tuple[RuleStatus, str]]:
    results = run_rule(NoLaterAddenda(), r7_context(*addenda, **records))
    return [(result.status, result.code) for result in results]


KAIC = {"interrupting_rating": "65 kAIC"}


def test_no_addenda_passes_citing_the_approval() -> None:
    (result,) = run_rule(NoLaterAddenda(), r7_context())
    assert (result.status, result.code) == (RuleStatus.PASS, "R7.no_addenda")
    assert result.evidence[0].doc_id == stamp("B", D2).doc_id
    assert result.inputs["approval_date"] == D2.isoformat()


@pytest.mark.parametrize(
    ("types", "changes", "day", "expected"),
    [
        # Adversarial case 7: an addendum after approval changes the kAIC requirement.
        ([SWGR], KAIC, D3, (RuleStatus.FAIL, "R7.addendum_after_approval")),
        (None, KAIC, D3, (RuleStatus.FAIL, "R7.addendum_after_approval")),
        ([SWGR], None, D3, (RuleStatus.FAIL, "R7.addendum_after_approval")),
        ([SWGR], KAIC, D1, (RuleStatus.PASS, "R7.no_later_addenda")),
        (
            [PackageType.TRANSFORMER],
            {"impedance": "6.5%"},
            D3,
            (RuleStatus.PASS, "R7.no_later_addenda"),
        ),
        (None, {"impedance": "6.5%"}, D3, (RuleStatus.PASS, "R7.no_later_addenda")),
        # The adversarial case 2 pattern: a non-critical change after approval only is noted.
        ([SWGR], {"ship_to": "North yard, gate 5"}, D3, (RuleStatus.PASS, "R7.no_later_addenda")),
        (None, None, D3, (RuleStatus.UNRESOLVED, "R7.relevance_unclear")),
        ([SWGR], KAIC, None, (RuleStatus.UNRESOLVED, "R7.addendum_date_unknown")),
        ([SWGR], KAIC, D2, (RuleStatus.UNRESOLVED, "R7.addendum_same_day")),
    ],
)
def test_relevant_addendum_after_approval_fails(
    types: list[PackageType] | None,
    changes: dict[str, str] | None,
    day: date | None,
    expected: tuple[RuleStatus, str],
) -> None:
    (result,) = run_rule(
        NoLaterAddenda(), r7_context(addendum("3", day, types=types, changes=changes))
    )
    assert (result.status, result.code) == expected
    assert (result.handoff is None) == (result.status is RuleStatus.PASS)
    if result.status is not RuleStatus.UNRESOLVED:
        assert any(e.doc_id == "addendum-3" for e in result.evidence)


def test_failure_cites_the_addendum_and_the_approval_and_goes_to_the_engineer() -> None:
    (result,) = run_rule(NoLaterAddenda(), r7_context(addendum("3", D3, changes=KAIC)))
    assert result.status is RuleStatus.FAIL
    quotes = [e.quote for e in result.evidence]
    assert f"Issued {D3.isoformat()}" in quotes
    assert "65 kAIC" in quotes
    assert D2.isoformat() in quotes
    assert result.handoff is not None
    assert result.handoff.role is Role.ENGINEER_OF_RECORD
    assert "addendum 3" in result.handoff.evidence_needed


def test_addendum_after_as_of_is_not_known_yet() -> None:
    later = addendum("4", date(2026, 12, 20), types=[SWGR], changes=KAIC)
    assert r7(later) == [(RuleStatus.PASS, "R7.no_addenda")]


def test_policy_can_make_a_change_release_critical() -> None:
    policy = make_policy(configuration={"critical_overrides": {"switchgear": {"ship_to": True}}})
    found = addendum("5", D3, types=[SWGR], changes={"ship_to": "North yard, gate 5"})
    (result,) = run_rule(NoLaterAddenda(), r7_context(found, policy=policy))
    assert (result.status, result.code) == (RuleStatus.FAIL, "R7.addendum_after_approval")


def test_the_earliest_stamp_on_the_reviewed_revision_is_the_approval() -> None:
    between = addendum("6", date(2026, 9, 1), changes=KAIC)
    assert r7(between, stamps=[stamp("B", D3), stamp("B", D2)]) == [
        (RuleStatus.FAIL, "R7.addendum_after_approval")
    ]


def test_relevant_addendum_without_a_review_needs_the_engineer() -> None:
    (result,) = run_rule(NoLaterAddenda(), r7_context(addendum("3", D3, changes=KAIC), stamps=[]))
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R7.not_reviewed")
    assert result.handoff is not None
    assert result.handoff.role is Role.ENGINEER_OF_RECORD


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (KAIC, (RuleStatus.UNRESOLVED, "R7.approval_date_unknown")),
        ({"impedance": "6.5%"}, (RuleStatus.PASS, "R7.no_later_addenda")),
    ],
)
def test_unreadable_approval_date_matters_only_for_relevant_addenda(
    changes: dict[str, str], expected: tuple[RuleStatus, str]
) -> None:
    review = stamp("B", D2)
    assert review.stamp_date is not None
    blurred = review.model_copy(
        update={"stamp_date": review.stamp_date.model_copy(update={"confidence": 0.3})}
    )
    assert r7(addendum("3", D1, changes=changes), stamps=[blurred]) == [expected]


def test_no_records_at_all_is_unresolved_not_passed() -> None:
    (result,) = run_rule(NoLaterAddenda(), make_context())
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R7.no_records")


def test_stated_types_without_a_citation_are_unclear() -> None:
    found = addendum("7", D3, types=[PackageType.TRANSFORMER], changes={"impedance": "6.5%"})
    found = found.model_copy(update={"affected_evidence": None})
    assert r7(found) == [(RuleStatus.UNRESOLVED, "R7.relevance_unclear")]


def test_predating_addendum_passes_on_document_citations() -> None:
    (result,) = run_rule(NoLaterAddenda(), r7_context(addendum("3", D1, changes=KAIC)))
    assert result.status is RuleStatus.PASS
    assert {e.doc_id for e in result.evidence} == {"addendum-3", stamp("B", D2).doc_id}
    assert all(e.kind is EvidenceKind.DOCUMENT for e in result.evidence)


# --- R8: commercial prerequisites ------------------------------------------------------


def commercial(
    price: bool | None, deposit: bool | None, *, confidence: float = 1.0
) -> CommercialStatus:
    doc = "email-deposit-received"

    def read(value: bool | None, quote: str) -> Grounded[bool] | None:
        if value is None:
            return None
        return Grounded[bool](value=value, evidence=cite(quote, doc_id=doc), confidence=confidence)

    return CommercialStatus(
        doc_id=doc,
        price_confirmed=read(price, "Price confirmed at USD 1,207,500"),
        deposit_paid=read(deposit, "Deposit received"),
    )


def r8(policy: Policy, status: CommercialStatus | None) -> dict[str | None, tuple[RuleStatus, str]]:
    results = run_rule(CommercialPrerequisitesMet(), make_context(policy, commercial=status))
    return {result.subject: (result.status, result.code) for result in results}


def requiring(price: bool, deposit: bool) -> Policy:
    return make_policy(commercial={"require_confirmed_price": price, "require_deposit": deposit})


def test_optional_prerequisites_pass_on_the_policy_line() -> None:
    results = run_rule(CommercialPrerequisitesMet(), make_context())
    assert [(r.subject, r.status, r.code) for r in results] == [
        ("price", RuleStatus.PASS, "R8.price_not_required"),
        ("deposit", RuleStatus.PASS, "R8.deposit_not_required"),
    ]
    for result in results:
        (evidence,) = result.evidence
        assert evidence.kind is EvidenceKind.POLICY
        assert evidence.quote.endswith(": false")


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (None, {"price": "R8.price_missing", "deposit": "R8.deposit_missing"}),
        (commercial(None, None), {"price": "R8.price_missing", "deposit": "R8.deposit_missing"}),
        (
            commercial(False, False),
            {"price": "R8.price_not_confirmed", "deposit": "R8.deposit_not_paid"},
        ),
        (
            commercial(True, True, confidence=0.4),
            {"price": "R8.price_unverified", "deposit": "R8.deposit_unverified"},
        ),
    ],
)
def test_required_prerequisite_that_is_not_shown_fails(
    status: CommercialStatus | None, expected: dict[str, str]
) -> None:
    results = run_rule(
        CommercialPrerequisitesMet(), make_context(requiring(True, True), commercial=status)
    )
    assert {r.subject: (r.status, r.code) for r in results} == {
        subject: (RuleStatus.FAIL, code) for subject, code in expected.items()
    }
    for result in results:
        assert any(e.kind is EvidenceKind.POLICY for e in result.evidence)
        assert result.handoff is not None


def test_required_prerequisites_on_file_pass_with_both_citations() -> None:
    results = run_rule(
        CommercialPrerequisitesMet(),
        make_context(requiring(True, True), commercial=commercial(True, True)),
    )
    assert [(r.status, r.code) for r in results] == [
        (RuleStatus.PASS, "R8.price_confirmed"),
        (RuleStatus.PASS, "R8.deposit_paid"),
    ]
    for result in results:
        kinds = [e.kind for e in result.evidence]
        assert kinds == [EvidenceKind.DOCUMENT, EvidenceKind.POLICY]


def test_each_prerequisite_follows_its_own_setting() -> None:
    assert r8(requiring(True, False), commercial(True, None)) == {
        "price": (RuleStatus.PASS, "R8.price_confirmed"),
        "deposit": (RuleStatus.PASS, "R8.deposit_not_required"),
    }
    assert r8(requiring(False, True), commercial(None, False)) == {
        "price": (RuleStatus.PASS, "R8.price_not_required"),
        "deposit": (RuleStatus.FAIL, "R8.deposit_not_paid"),
    }


def test_r8_is_never_unresolved() -> None:
    for policy in (requiring(a, b) for a in (True, False) for b in (True, False)):
        for status in (None, commercial(None, None), commercial(True, False, confidence=0.1)):
            outcomes = r8(policy, status)
            assert RuleStatus.UNRESOLVED not in {s for s, _ in outcomes.values()}
