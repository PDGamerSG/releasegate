"""Release rules R7 to R10 on synthetic records with cited inputs."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

from releasegate_core.enums import (
    AuthorityAction,
    DocType,
    EvidenceKind,
    PackageType,
    Role,
    RuleStatus,
    ToolName,
)
from releasegate_core.policy import Policy
from releasegate_core.records import (
    Addendum,
    AuthorityEntry,
    CommercialStatus,
    Delegation,
    ExtractionIssue,
    Grounded,
    PoRevision,
    ReleaseAuthorization,
    SourceDocument,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.authority import check_authority
from releasegate_rules.checks import (
    CommercialPrerequisitesMet,
    EarlyReleaseException,
    EvidenceComplete,
    NoLaterAddenda,
    released_scope,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.registry import run_rule
from releasegate_rules.result import RuleResult

from . import authority_records as auth
from .conftest import cite, make_context, make_policy, make_records
from .test_controlling import D1, D2, D3, g, stamp, sub
from .test_controlling import po as po_revision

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


# --- R9: early or partial release ------------------------------------------------------

GEN = "GEN-D105"
SIGNED = date(2026, 11, 27)
WINDOW = (date(2026, 11, 28), date(2027, 1, 11))


def release(
    signer: str = auth.OWNER,
    *,
    scope: str = "sections 1 and 2",
    sections: list[int] | None = None,
    tag: str | None = GEN,
    signed: date | None = SIGNED,
    window: tuple[date | None, date | None] = WINDOW,
    doc: str = "email-early-release",
) -> ReleaseAuthorization:
    start, until = window
    return ReleaseAuthorization(
        doc_id=doc,
        package_tag=g(tag, f"Re: {tag} early release request", doc) if tag else None,
        signer_name=g(signer, signer, doc),
        signed_date=g(signed, signed.isoformat(), doc) if signed else None,
        scope_text=g(scope, scope, doc),
        sections=sections,
        valid_from=g(start, start.isoformat(), doc) if start else None,
        valid_until=g(until, until.isoformat(), doc) if until else None,
    )


def delta_policy(**overrides: Any) -> Policy:
    return make_policy(project_id="DELTA", timezone="America/Chicago", **overrides)


def r9_context(
    *releases: ReleaseAuthorization,
    policy: Policy | None = None,
    matrix: list[AuthorityEntry] | None = None,
    delegations: list[Delegation] | None = None,
    po: PoRevision | None = None,
    **records: Any,
) -> RuleContext:
    fields: dict[str, Any] = {
        "project_id": "DELTA",
        "package_id": GEN,
        "package_type": PackageType.GENERATOR,
        "po_revisions": [po or auth.po()],
        "submittal_revisions": [auth.submittal()],
        "authority_entries": auth.MATRIX if matrix is None else matrix,
        "delegations": delegations or [],
        "release_authorizations": list(releases),
    }
    return RuleContext(
        records=make_records(**{**fields, **records}), policy=policy or delta_policy()
    )


def r9(*releases: ReleaseAuthorization, **kwargs: Any) -> list[tuple[RuleStatus, str]]:
    results = run_rule(EarlyReleaseException(), r9_context(*releases, **kwargs))
    return [(r.status, r.code) for r in results]


def test_no_authorization_passes_as_not_requested_on_the_policy_line() -> None:
    (result,) = run_rule(EarlyReleaseException(), r9_context())
    assert (result.status, result.code) == (RuleStatus.PASS, "R9.not_requested")
    (evidence,) = result.evidence
    assert evidence.kind is EvidenceKind.POLICY
    assert evidence.quote == "early_release.allowed: true"
    assert released_scope(result) is None


def test_valid_partial_release_states_its_scope_exactly() -> None:
    (result,) = run_rule(EarlyReleaseException(), r9_context(release(sections=[2, 1])))
    assert (result.status, result.code) == (RuleStatus.PASS, "R9.partial_release")
    assert result.subject == "email-early-release"
    assert result.inputs["scope"] == "sections 1 and 2"
    assert result.inputs["sections"] == "1,2"
    assert released_scope(result) == ("sections 1 and 2", [1, 2])
    quotes = [e.quote for e in result.evidence]
    assert quotes[0] == "sections 1 and 2"
    assert auth.OWNER in quotes
    assert WINDOW[1].isoformat() in quotes
    assert any(e.kind is EvidenceKind.POLICY for e in result.evidence)


def test_component_scope_without_section_numbers_is_exact() -> None:
    scope = "power modules and battery cabinets only"
    (result,) = run_rule(EarlyReleaseException(), r9_context(release(scope=scope)))
    assert (result.status, result.code) == (RuleStatus.PASS, "R9.partial_release")
    assert (result.inputs["scope"], result.inputs["sections"]) == (scope, "")


OWN_DEL = "OWN-DEL-D105"


def owner_delegation(end: date, types: list[PackageType] | None = None) -> Delegation:
    return auth.delegation(
        date(2026, 11, 13),
        end,
        to=auth.OWNER_DELEGATE,
        by=auth.OWNER,
        role=Role.OWNER_REPRESENTATIVE,
        types=types if types is not None else [PackageType.GENERATOR],
        actions=[AuthorityAction.EARLY_RELEASE],
        reference=OWN_DEL,
    )


@pytest.mark.parametrize(
    ("delegated", "expected"),
    [
        # Adversarial case 6: partial release by email, with and without valid delegation.
        (owner_delegation(date(2026, 12, 11)), (RuleStatus.PASS, "R9.partial_release")),
        (owner_delegation(date(2026, 11, 26)), (RuleStatus.FAIL, "R9.signer_not_authorized")),
        (
            owner_delegation(date(2026, 12, 11), [PackageType.SWITCHGEAR]),
            (RuleStatus.FAIL, "R9.signer_not_authorized"),
        ),
    ],
)
def test_release_by_a_delegate_needs_a_delegation_in_force(
    delegated: Delegation, expected: tuple[RuleStatus, str]
) -> None:
    (result,) = run_rule(
        EarlyReleaseException(),
        r9_context(release(auth.OWNER_DELEGATE, sections=[1, 2]), delegations=[delegated]),
    )
    assert (result.status, result.code) == expected
    if result.status is RuleStatus.FAIL:
        assert result.handoff is not None
        assert result.handoff.role is Role.OWNER_REPRESENTATIVE
        assert any(e.doc_id == OWN_DEL.lower() for e in result.evidence)


def test_signer_without_early_release_authority_fails() -> None:
    assert r9(release("Zara Eskildsen", sections=[1, 2])) == [
        (RuleStatus.FAIL, "R9.signer_not_authorized")
    ]


def test_policy_decides_which_roles_may_authorize_early_release() -> None:
    manager = auth.row("Bram Eskildsen", Role.PROJECT_MANAGER, [AuthorityAction.EARLY_RELEASE])
    by_manager = release("Bram Eskildsen", sections=[1, 2])
    assert r9(by_manager, matrix=[*auth.MATRIX, manager]) == [
        (RuleStatus.FAIL, "R9.role_not_permitted")
    ]
    beta_like = delta_policy(
        early_release={"authorized_roles": ["owner_representative", "project_manager"]}
    )
    assert r9(by_manager, matrix=[*auth.MATRIX, manager], policy=beta_like) == [
        (RuleStatus.PASS, "R9.partial_release")
    ]


@pytest.mark.parametrize(
    ("window", "expected"),
    [
        ((date(2026, 11, 1), date(2026, 11, 30)), (RuleStatus.FAIL, "R9.expired")),
        ((date(2026, 12, 10), date(2027, 1, 11)), (RuleStatus.FAIL, "R9.not_yet_valid")),
        ((date(2026, 11, 28), None), (RuleStatus.UNRESOLVED, "R9.window_unstated")),
        ((None, date(2027, 1, 11)), (RuleStatus.PASS, "R9.partial_release")),
    ],
)
def test_release_must_be_in_force_as_of(
    window: tuple[date | None, date | None], expected: tuple[RuleStatus, str]
) -> None:
    assert r9(release(sections=[1, 2], window=window)) == [expected]


@pytest.mark.parametrize(
    ("scope", "sections"),
    [
        ("sections as needed", None),
        ("partial release", None),
        ("two sections", None),
        ("sections 1 or 2", None),
        ("release GEN-D105 early", None),
        ("the items listed below", None),
        ("sections 1 and 2 etc.", [1, 2]),
        ("sections", []),
    ],
)
def test_ambiguous_scope_wording_is_unresolved(scope: str, sections: list[int] | None) -> None:
    (result,) = run_rule(
        EarlyReleaseException(), r9_context(release(scope=scope, sections=sections))
    )
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R9.scope_ambiguous")
    assert result.handoff is not None
    assert result.handoff.question is not None


def test_sections_the_order_does_not_have_are_out_of_scope() -> None:
    doc = "po-swgr"
    lineup = PoRevision(
        doc_id=doc,
        po_number=g("PO-DEL-2303", "PO-DEL-2303", doc),
        revision=g("0", "Revision 0", doc),
        revision_date=g(date(2026, 4, 27), "2026-04-27", doc),
        executed=g(True, "Signed", doc),
        total_value=g(auth.VALUE, "722,000", doc),
        attributes={"number_of_sections": g("4", "4 sections", doc)},
    )
    swgr: dict[str, Any] = {
        "package_id": "SWGR-D101",
        "package_type": PackageType.SWITCHGEAR,
        "po": lineup,
    }
    beyond = release(scope="sections 4 and 5", sections=[4, 5], tag="SWGR-D101")
    within = release(scope="sections 1-2", sections=[1, 2], tag="SWGR-D101")
    assert r9(beyond, **swgr) == [(RuleStatus.FAIL, "R9.out_of_scope")]
    assert r9(within, **swgr) == [(RuleStatus.PASS, "R9.partial_release")]


def test_policy_that_disallows_early_release_fails_it() -> None:
    no_early = delta_policy(early_release={"allowed": False})
    (result,) = run_rule(
        EarlyReleaseException(), r9_context(release(sections=[1, 2]), policy=no_early)
    )
    assert (result.status, result.code) == (RuleStatus.FAIL, "R9.not_allowed")
    assert any(e.quote == "early_release.allowed: false" for e in result.evidence)


def test_only_authorizations_for_this_package_known_as_of_count() -> None:
    later = release(sections=[1, 2], signed=date(2026, 12, 20))
    other = release(sections=[1, 2], tag="SWGR-D101")
    assert r9(later, other) == [(RuleStatus.PASS, "R9.not_requested")]
    assert r9(release(sections=[1, 2], tag=None)) == [(RuleStatus.UNRESOLVED, "R9.package_unclear")]


def test_unclear_signer_or_missing_matrix_is_unresolved() -> None:
    (unclear,) = run_rule(
        EarlyReleaseException(), r9_context(release("Y. Zielinski", sections=[1, 2]))
    )
    assert (unclear.status, unclear.code) == (
        RuleStatus.UNRESOLVED,
        "R9.signer_authority_unknown",
    )
    assert unclear.handoff is not None
    assert unclear.handoff.role is Role.DOCUMENT_CONTROLLER
    assert unclear.handoff.question is not None
    (no_matrix,) = run_rule(
        EarlyReleaseException(), r9_context(release(sections=[1, 2]), matrix=[])
    )
    assert no_matrix.status is RuleStatus.UNRESOLVED
    assert no_matrix.handoff is not None
    assert no_matrix.handoff.role is Role.PROJECT_MANAGER


def test_low_confidence_scope_is_unresolved() -> None:
    found = release(sections=[1, 2])
    shaky = found.model_copy(
        update={"scope_text": found.scope_text.model_copy(update={"confidence": 0.5})}
    )
    assert r9(shaky) == [(RuleStatus.UNRESOLVED, "R9.low_confidence")]


def test_tool_4_output_in_the_context_is_used() -> None:
    ctx = r9_context(release(sections=[1, 2]))
    without_owner = ctx.records.model_copy(
        update={"authority_entries": [auth.MATRIX[0], auth.MATRIX[2]]}
    )
    refused = check_authority(
        without_owner, resolve_controlling_records(without_owner, ctx.policy), ctx.policy
    )
    supplied = ctx.model_copy(update={"outputs": {ToolName.CHECK_AUTHORITY: refused}})
    (result,) = run_rule(EarlyReleaseException(), supplied)
    assert (result.status, result.code) == (RuleStatus.FAIL, "R9.signer_not_authorized")


def test_email_send_time_decides_whether_a_release_is_known_yet() -> None:
    sent = datetime.fromisoformat("2026-12-04T10:00:00+00:00")
    found = release(sections=[1, 2], signed=None).model_copy(
        update={"signed_at": g(sent, sent.isoformat(), "email-early-release")}
    )
    assert r9(found) == [(RuleStatus.PASS, "R9.not_requested")]


# --- R10: evidence completeness -------------------------------------------------------

RATING = "interrupting_rating"
EVERYTHING = (
    "purchase_order,po_signature,po_configuration,submittal,submittal_configuration,"
    "review,disposition,review_date,reviewer,authority_matrix"
)


def rated[T: PoRevision | SubmittalRevision](record: T, **attributes: str) -> T:
    stated = {key: g(text, text, record.doc_id) for key, text in attributes.items()}
    return record.model_copy(update={"attributes": stated})


def signed_by(review: Stamp, name: str | None = auth.EOR) -> Stamp:
    reviewer = g(name, name, review.doc_id) if name else None
    return review.model_copy(update={"reviewer_name": reviewer})


ORDER = rated(po_revision("3", D1), **{RATING: "65 kAIC"})
SUBMITTAL = rated(sub("B", D1), **{RATING: "65 kAIC"})
REVIEW = signed_by(stamp("B", D2))


def complete(**overrides: Any) -> dict[str, Any]:
    records: dict[str, Any] = {
        "po_revisions": [ORDER],
        "submittal_revisions": [SUBMITTAL],
        "stamps": [REVIEW],
        "authority_entries": auth.MATRIX,
    }
    return {**records, **overrides}


def r10_results(**overrides: Any) -> tuple[RuleResult, ...]:
    return run_rule(EvidenceComplete(), make_context(**complete(**overrides)))


def r10(**overrides: Any) -> list[tuple[RuleStatus, str]]:
    return [(result.status, result.code) for result in r10_results(**overrides)]


def issue(doc_id: str, field: str, reason: str = "not_grounded") -> ExtractionIssue:
    return ExtractionIssue(doc_id=doc_id, field=field, reason=reason, detail="no span", page=2)


def test_complete_package_passes_citing_every_prerequisite() -> None:
    (result,) = r10_results()
    assert (result.status, result.code) == (RuleStatus.PASS, "R10.complete")
    assert result.inputs["present"] == EVERYTHING
    cited = {e.doc_id for e in result.evidence}
    assert cited == {ORDER.doc_id, SUBMITTAL.doc_id, REVIEW.doc_id, "delta-authority-matrix"}
    assert result.handoff is None


def test_empty_package_is_unresolved_with_a_hand_off_for_each_missing_source() -> None:
    results = run_rule(EvidenceComplete(), make_context())
    found = {r.code: r for r in results}
    assert set(found) == {
        "R10.po_missing",
        "R10.submittal_missing",
        "R10.authority_matrix_missing",
    }
    assert {r.status for r in results} == {RuleStatus.UNRESOLVED}
    roles = {code: r.handoff.role for code, r in found.items() if r.handoff}
    assert roles == {
        "R10.po_missing": Role.BUYER,
        "R10.submittal_missing": Role.DOCUMENT_CONTROLLER,
        "R10.authority_matrix_missing": Role.PROJECT_MANAGER,
    }


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"po_revisions": []}, "R10.po_missing"),
        ({"submittal_revisions": [], "stamps": []}, "R10.submittal_missing"),
        ({"stamps": []}, "R10.review_missing"),
        ({"authority_entries": []}, "R10.authority_matrix_missing"),
        (
            {"po_revisions": [rated(po_revision("3", D1), nameplate="NP-1")]},
            "R10.po_configuration_missing",
        ),
        ({"submittal_revisions": [sub("B", D1)]}, "R10.submittal_configuration_missing"),
        ({"stamps": [stamp("B", D2)]}, "R10.reviewer_unread"),
        (
            {"stamps": [signed_by(REVIEW).model_copy(update={"disposition": None})]},
            "R10.disposition_unread",
        ),
    ],
)
def test_each_missing_prerequisite_is_unresolved_never_failed(
    overrides: dict[str, Any], code: str
) -> None:
    results = r10_results(**overrides)
    assert [(r.status, r.code) for r in results] == [(RuleStatus.UNRESOLVED, code)]
    (result,) = results
    assert result.handoff is not None
    assert result.handoff.evidence_needed


def test_an_unread_signature_is_not_a_source_for_execution() -> None:
    unread = rated(po_revision("3", D1, executed=None), **{RATING: "65 kAIC"})
    codes = r10(po_revisions=[unread])
    assert (RuleStatus.UNRESOLVED, "R10.po_signature_unread") in codes
    assert RuleStatus.PASS not in {status for status, _ in codes}


def test_dropped_critical_value_is_unresolved_even_when_the_rest_is_present() -> None:
    dropped = issue(ORDER.doc_id, f"attributes.{RATING}")
    (result,) = r10_results(issues=[dropped])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R10.extraction_issue")
    assert result.subject == f"{ORDER.doc_id}:attributes.{RATING}"
    assert result.inputs["present"] == EVERYTHING
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER
    assert "page 2" in result.handoff.evidence_needed


@pytest.mark.parametrize(
    "noise",
    [
        issue(ORDER.doc_id, "attributes.nameplate"),
        issue(ORDER.doc_id, "total_value", reason="missing"),
        issue("email-1", "body", reason="empty"),
        issue("email-1", "thread_order", reason="ambiguous"),
    ],
)
def test_issues_no_rule_decides_on_do_not_block(noise: ExtractionIssue) -> None:
    assert r10(issues=[noise]) == [(RuleStatus.PASS, "R10.complete")]


def test_dropped_value_limit_in_the_matrix_is_unresolved() -> None:
    # A value limit the extractor could not keep would read as "no limit" in R6.
    lost = issue("delta-authority-matrix", "value_limit", reason="unreadable")
    assert r10(issues=[lost]) == [(RuleStatus.UNRESOLVED, "R10.extraction_issue")]


def test_unreadable_scanned_stamp_asks_for_a_rescan_once() -> None:
    # SPEC §18 case 10: the stamp is a scan whose disposition could not be read.
    scanned = REVIEW.model_copy(update={"disposition": None})
    results = r10_results(
        stamps=[scanned], issues=[issue(REVIEW.doc_id, "stamp.disposition", "unreadable")]
    )
    assert [(r.status, r.code) for r in results] == [
        (RuleStatus.UNRESOLVED, "R10.disposition_unread")
    ]
    (result,) = results
    assert result.handoff is not None
    assert "rescan" in result.handoff.evidence_needed


def test_issue_on_a_duplicate_upload_does_not_count() -> None:
    # SPEC §18 case 12: the same PO uploaded twice; only the original is read.
    copy = SourceDocument(
        doc_id="po-copy",
        sha256="0" * 64,
        doc_type=DocType.PURCHASE_ORDER,
        file_name="PO 1001 rev 3 (1).pdf",
        duplicate_of=ORDER.doc_id,
    )
    noisy = issue("po-copy", f"attributes.{RATING}")
    assert r10(documents=[copy], issues=[noisy]) == [(RuleStatus.PASS, "R10.complete")]


def test_issues_on_other_packages_documents_are_skipped() -> None:
    other_type = addendum("4", D3, types=[PackageType.TRANSFORMER], changes={"kva": "2500"})
    other_release = ReleaseAuthorization(
        doc_id="email-release-xfmr",
        package_tag=g("XFMR-1", "XFMR-1", "email-release-xfmr"),
        scope_text=g("Core and coil", "Core and coil", "email-release-xfmr"),
    )
    old = stamp("A", D1)
    skipped = [
        issue(other_type.doc_id, "changes"),
        issue(other_release.doc_id, "valid_until"),
        issue(old.doc_id, "stamp.reviewer_name"),
    ]
    codes = r10(
        addenda=[other_type],
        release_authorizations=[other_release],
        submittal_revisions=[sub("A", date(2026, 5, 1)), SUBMITTAL],
        stamps=[old, REVIEW],
        issues=skipped,
    )
    assert codes == [(RuleStatus.PASS, "R10.complete")]


def test_issue_on_this_packages_addendum_or_release_is_unresolved() -> None:
    ours = addendum("5", D3, types=[SWGR], changes=KAIC)
    codes = r10(addenda=[ours], issues=[issue(ours.doc_id, "issue_date", "conflicting")])
    assert codes == [(RuleStatus.UNRESOLVED, "R10.extraction_issue")]


def test_r10_never_fails() -> None:
    cases: list[dict[str, Any]] = [
        {},
        {"po_revisions": [], "submittal_revisions": [], "stamps": [], "authority_entries": []},
        {"issues": [issue(ORDER.doc_id, "executed", "conflicting")]},
        {"stamps": [stamp("B", D2), stamp("Z", D2)]},
    ]
    for case in cases:
        assert all(r.status is not RuleStatus.FAIL for r in r10_results(**case))
