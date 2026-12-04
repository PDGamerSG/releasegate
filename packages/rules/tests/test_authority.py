"""check_authority: signers checked against the matrix and delegations. Synthetic."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from releasegate_core.enums import AuthorityAction, PackageType, Role, RuleStatus
from releasegate_core.records import Delegation
from releasegate_rules.authority import (
    Basis,
    NameMatch,
    Unknown,
    Verdict,
    actions_in_text,
    compare_names,
)

from .authority_records import (
    EOR,
    MATRIX,
    OWNER,
    OWNER_DELEGATE,
    PE,
    SIGNED,
    delegation,
    release_by,
    row,
    run,
    stamp_by,
)

# --- names and actions ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("Carys Lindqvist", "carys  lindqvist", NameMatch.SAME),
        ("Carys Lindqvist", "Lindqvist, Carys", NameMatch.SAME),
        ("Carys Lindqvist", "Dr. Carys Lindqvist, P.E.", NameMatch.SAME),
        ("Carys Lindqvist", "C. Lindqvist", NameMatch.UNCLEAR),
        ("Carys Lindqvist", "Bram Zielinski", NameMatch.DIFFERENT),
        ("Carys Lindqvist", "Carys Zielinski", NameMatch.DIFFERENT),
        ("Carys Lindqvist", "", NameMatch.UNCLEAR),
    ],
)
def test_compare_names(a: str, b: str, expected: NameMatch) -> None:
    assert compare_names(a, b) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("approve shop drawings and submittals", {AuthorityAction.APPROVE_SUBMITTAL}),
        ("authorize early or partial release", {AuthorityAction.EARLY_RELEASE}),
        ("authorize release to manufacture", {AuthorityAction.RELEASE_TO_MANUFACTURE}),
        ("approve purchase order changes", {AuthorityAction.APPROVE_CHANGE_ORDER}),
        ("attend coordination meetings", set[AuthorityAction]()),
    ],
)
def test_actions_in_text(text: str, expected: set[AuthorityAction]) -> None:
    assert actions_in_text(text) == expected


# --- matrix rows ----------------------------------------------------------------------


def test_engineer_of_record_in_the_matrix_is_authorized() -> None:
    result = run([stamp_by(EOR)])
    [check] = result.checks
    assert check.verdict is Verdict.AUTHORIZED
    assert check.basis is Basis.MATRIX
    assert check.role is Role.ENGINEER_OF_RECORD
    [requirement] = result.roles
    assert requirement.role is Role.ENGINEER_OF_RECORD
    assert requirement.status is RuleStatus.PASS
    assert result.approval_status is RuleStatus.PASS


def test_signer_missing_from_matrix_without_delegation_fails() -> None:
    result = run([stamp_by("Bram Zielinski")])
    [check] = result.checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "not in the authority matrix" in check.detail
    assert result.approval_status is RuleStatus.FAIL


def test_row_that_does_not_allow_the_action_fails() -> None:
    result = run([stamp_by("Zara Eskildsen")])
    [check] = result.checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "approve PO changes; not approve submittals" in check.detail


def test_row_for_other_package_types_fails() -> None:
    matrix = [row(EOR, Role.ENGINEER_OF_RECORD, types=[PackageType.TRANSFORMER])]
    [check] = run([stamp_by(EOR)], matrix=matrix).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "covers transformer packages, not generator" in check.detail


def test_row_value_limit_below_the_order_fails_and_unknown_value_abstains() -> None:
    matrix = [row(EOR, Role.ENGINEER_OF_RECORD, limit=500_000)]
    [check] = run([stamp_by(EOR)], matrix=matrix).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "limited to 500,000, below the order value 722,000" in check.detail
    [check] = run([stamp_by(EOR)], matrix=matrix, value=None).checks
    assert check.verdict is Verdict.UNKNOWN
    assert check.unknowns == [Unknown.VALUE_UNKNOWN]


def test_row_out_of_force_on_the_signing_date_fails() -> None:
    ended = [row(EOR, Role.ENGINEER_OF_RECORD, end=SIGNED - timedelta(days=1))]
    [check] = run([stamp_by(EOR)], matrix=ended).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "ended on 2026-06-16" in check.detail
    later = [row(EOR, Role.ENGINEER_OF_RECORD, start=SIGNED + timedelta(days=1))]
    [check] = run([stamp_by(EOR)], matrix=later).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    on_the_day = [row(EOR, Role.ENGINEER_OF_RECORD, start=SIGNED, end=SIGNED)]
    [check] = run([stamp_by(EOR)], matrix=on_the_day).checks
    assert check.verdict is Verdict.AUTHORIZED


def test_row_actions_are_read_from_scope_text_when_not_listed() -> None:
    worded = [row(EOR, Role.ENGINEER_OF_RECORD, [], scope="approve shop drawings")]
    assert run([stamp_by(EOR)], matrix=worded).checks[0].verdict is Verdict.AUTHORIZED
    silent = [row(EOR, Role.ENGINEER_OF_RECORD, [])]
    [check] = run([stamp_by(EOR)], matrix=silent).checks
    assert check.verdict is Verdict.UNKNOWN
    assert check.unknowns == [Unknown.ACTIONS_UNSTATED]


def test_printed_role_that_differs_from_the_matrix_is_reported() -> None:
    [check] = run([stamp_by(EOR, role=Role.PROJECT_ENGINEER)]).checks
    assert check.role is Role.ENGINEER_OF_RECORD
    assert "prints project engineer" in check.detail


# --- abstaining -----------------------------------------------------------------------


def test_missing_matrix_is_unresolved() -> None:
    result = run([stamp_by(EOR)], matrix=[])
    assert not result.matrix_present
    [check] = result.checks
    assert check.verdict is Verdict.UNKNOWN
    assert check.unknowns == [Unknown.NO_MATRIX]
    assert result.approval_status is RuleStatus.UNRESOLVED


def test_loosely_matching_name_is_unresolved() -> None:
    [check] = run([stamp_by("C. Lindqvist")]).checks
    assert check.verdict is Verdict.UNKNOWN
    assert Unknown.IDENTITY_UNCLEAR in check.unknowns
    assert "'Carys Lindqvist'" in check.detail


def test_unreadable_signer_is_unresolved() -> None:
    [check] = run([stamp_by(None)]).checks
    assert check.verdict is Verdict.UNKNOWN
    assert check.unknowns == [Unknown.SIGNER_UNREADABLE]


def test_unknown_signing_date_is_unresolved() -> None:
    [check] = run([stamp_by(EOR, day=None)]).checks
    assert check.verdict is Verdict.UNKNOWN
    assert Unknown.DATE_UNKNOWN in check.unknowns


def test_without_a_stamp_there_is_nothing_to_approve() -> None:
    result = run([])
    assert not result.checks
    assert result.problems
    assert result.approval_status is RuleStatus.UNRESOLVED


# --- delegations ----------------------------------------------------------------------


def test_delegation_that_ended_the_day_before_signing_fails() -> None:
    """Adversarial case 5."""
    result = run([stamp_by(PE)], delegations=[delegation(date(2026, 6, 3), date(2026, 6, 16))])
    [check] = result.checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "delegation DEL-D105 ended on 2026-06-16, 1 day before the signature" in check.detail
    assert result.approval_status is RuleStatus.FAIL
    assert result.roles[0].status is RuleStatus.FAIL
    assert check.evidence[0].doc_id == "dt-510"
    assert any(e.doc_id == "del-d105" and e.quote == "2026-06-16" for e in check.evidence)


def test_valid_delegation_authorizes_in_the_delegated_role() -> None:
    result = run([stamp_by(PE)], delegations=[delegation(date(2026, 6, 3), date(2026, 6, 30))])
    [check] = result.checks
    assert check.verdict is Verdict.AUTHORIZED
    assert check.basis is Basis.DELEGATION
    assert check.role is Role.ENGINEER_OF_RECORD
    assert result.approval_status is RuleStatus.PASS


def test_delegation_starting_after_the_signature_fails() -> None:
    [check] = run(
        [stamp_by(PE)], delegations=[delegation(date(2026, 6, 18), date(2026, 7, 9))]
    ).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "starts on 2026-06-18, 1 day after the signature" in check.detail


def test_delegation_for_other_package_types_fails() -> None:
    out_of_scope = delegation(
        date(2026, 6, 3), date(2026, 6, 30), types=[PackageType.SWITCHGEAR, PackageType.ATS]
    )
    [check] = run([stamp_by(PE)], delegations=[out_of_scope]).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "covers switchgear, ats packages, not generator" in check.detail


def test_delegation_capped_below_the_order_value_fails() -> None:
    capped = delegation(date(2026, 6, 3), date(2026, 6, 30), limit=361_000)
    [check] = run([stamp_by(PE)], delegations=[capped]).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "limited to 361,000" in check.detail


def test_delegation_without_dates_is_unresolved() -> None:
    [check] = run([stamp_by(PE)], delegations=[delegation(None, None)]).checks
    assert check.verdict is Verdict.UNKNOWN
    assert Unknown.WINDOW_UNSTATED in check.unknowns


def test_nobody_delegates_more_than_they_hold() -> None:
    unauthorized = delegation(date(2026, 6, 3), date(2026, 6, 30), by="Bram Zielinski")
    [check] = run([stamp_by(PE)], delegations=[unauthorized]).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "delegator Bram Zielinski has no matrix authority" in check.detail
    narrow = [row(EOR, Role.ENGINEER_OF_RECORD, types=[PackageType.TRANSFORMER])]
    [check] = run(
        [stamp_by(PE)], matrix=narrow, delegations=[delegation(date(2026, 6, 3), date(2026, 6, 30))]
    ).checks
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "covers transformer packages" in check.detail


def test_matrix_authority_wins_over_an_expired_delegation() -> None:
    matrix = [*MATRIX, row(PE, Role.PROJECT_ENGINEER)]
    result = run(
        [stamp_by(PE)],
        matrix=matrix,
        delegations=[delegation(date(2026, 6, 3), date(2026, 6, 16))],
    )
    [check] = result.checks
    assert check.verdict is Verdict.AUTHORIZED
    assert check.role is Role.PROJECT_ENGINEER
    # Authorized, but not as the engineer of record the policy requires.
    assert result.roles[0].status is RuleStatus.FAIL
    assert result.approval_status is RuleStatus.FAIL


# --- releases and time zones ----------------------------------------------------------


def test_release_by_the_owners_representative_is_authorized() -> None:
    result = run([stamp_by(EOR)], releases=[release_by(OWNER, day=date(2026, 11, 24))])
    [release] = result.releases
    assert release.verdict is Verdict.AUTHORIZED
    assert release.role is Role.OWNER_REPRESENTATIVE
    assert result.approval_status is RuleStatus.PASS


def test_release_by_someone_without_release_authority_fails() -> None:
    result = run([stamp_by(EOR)], releases=[release_by(EOR, day=date(2026, 11, 24))])
    [release] = result.releases
    assert release.verdict is Verdict.NOT_AUTHORIZED
    # A release check does not decide approver authority (R6); R9 reads it.
    assert result.approval_status is RuleStatus.PASS


def owner_delegation(zone: str) -> list[Delegation]:
    return [
        delegation(
            date(2026, 11, 13),
            date(2026, 12, 11),
            to=OWNER_DELEGATE,
            by=OWNER,
            role=Role.OWNER_REPRESENTATIVE,
            actions=[AuthorityAction.EARLY_RELEASE],
            limit=None,
            zone=zone,
            reference="OWN-DEL-D108",
        )
    ]


def test_delegation_window_is_read_in_the_delegations_time_zone() -> None:
    # 23:30 in Chicago on the last day of the window is 05:30 UTC the next day.
    sent = datetime(2026, 12, 12, 5, 30, tzinfo=UTC)
    release = release_by(OWNER_DELEGATE, at=sent)
    chicago = run(
        [stamp_by(EOR)], delegations=owner_delegation("America/Chicago"), releases=[release]
    )
    assert chicago.releases[0].verdict is Verdict.AUTHORIZED
    kolkata = run([stamp_by(EOR)], delegations=owner_delegation("Asia/Kolkata"), releases=[release])
    [check] = kolkata.releases
    assert check.verdict is Verdict.NOT_AUTHORIZED
    assert "ended on 2026-12-11, 1 day before the signature on 2026-12-12" in check.detail


def test_delegation_without_a_zone_uses_the_project_zone() -> None:
    sent = datetime(2026, 12, 12, 5, 30, tzinfo=UTC)
    result = run(
        [stamp_by(EOR)],
        delegations=owner_delegation(""),
        releases=[release_by(OWNER_DELEGATE, at=sent)],
    )
    assert result.releases[0].verdict is Verdict.AUTHORIZED  # project zone is Chicago


# --- required roles -------------------------------------------------------------------


def test_owner_furnished_package_also_needs_the_owners_representative() -> None:
    result = run([stamp_by(EOR)], owner_furnished=True)
    statuses = {r.role: r.status for r in result.roles}
    assert statuses == {
        Role.ENGINEER_OF_RECORD: RuleStatus.PASS,
        Role.OWNER_REPRESENTATIVE: RuleStatus.FAIL,
    }
    assert result.approval_status is RuleStatus.FAIL
    both = run(
        [stamp_by(EOR), stamp_by(OWNER, doc="dt-511")],
        owner_furnished=True,
    )
    assert {r.status for r in both.roles} == {RuleStatus.PASS}
    assert both.approval_status is RuleStatus.PASS


def test_required_roles_cite_the_policy() -> None:
    result = run([stamp_by(EOR)])
    assert result.required_roles == [Role.ENGINEER_OF_RECORD]
    assert result.required_roles_evidence.quote == "approvals.required_roles: [engineer_of_record]"
