"""Rules R4 to R6 over the synthetic dev projects, built from their label facts.

Only the dev split (eval/splits.yaml) is used. Records come from the generator's labels,
the values a perfect extraction would read, through the builders of the tool 3 and
tool 5 synthetic tests; stamps also carry the disposition the labels give, and
delegations are added from the labels. The labels do not record order values, so
delegation value limits are left out. Each rule must agree with the specialist it reads,
and each adversarial case must land where SPEC §18 says.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from releasegate_core.enums import AuthorityAction, Disposition, PackageType, Role, RuleStatus
from releasegate_core.records import Delegation, PackageRecords, Stamp
from releasegate_rules.authority import check_authority
from releasegate_rules.checks import ApproverAuthorized, ConfigurationMatches, ReviewNotesClosed
from releasegate_rules.configuration import MatchOutcome, match_configuration
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.notes import track_review_notes
from releasegate_rules.registry import run_rule

from . import test_configuration_synthetic as configuration
from . import test_notes_synthetic as notes
from .test_r4_r6 import overall

_OUTCOME = {
    MatchOutcome.MATCH: RuleStatus.PASS,
    MatchOutcome.MISMATCH: RuleStatus.FAIL,
    MatchOutcome.UNRESOLVED: RuleStatus.UNRESOLVED,
}


def scenario(project: str, tag: str) -> dict[str, Any]:
    data = json.loads((notes.LABELS / f"{project}.json").read_text())
    return next(s for s in data["scenarios"] if s["package_tag"] == tag)


def scenarios() -> list[Any]:
    found: list[Any] = []
    for project in notes.DEV_PROJECTS:
        data = json.loads((notes.LABELS / f"{project}.json").read_text())
        found += [
            pytest.param(project, s["package_tag"], id=f"{project}-{s['package_tag']}")
            for s in data["scenarios"]
        ]
    return found


def delegations(found: dict[str, Any]) -> list[Delegation]:
    result: list[Delegation] = []
    for document in found["documents"]:
        if document["doc_type"] != "delegation":
            continue
        facts, doc = document["facts"], document["doc_id"]
        start, end = facts["valid_from"], facts["valid_to"]
        result.append(
            Delegation(
                doc_id=doc,
                reference=notes.g(facts["reference"], facts["reference"], doc),
                from_person=notes.g(facts["delegator"], facts["delegator"], doc),
                to_person=notes.g(facts["delegate"], facts["delegate"], doc),
                role=notes.g(Role(facts["role"]), facts["role"], doc),
                start_date=notes.g(date.fromisoformat(start), start, doc),
                end_date=notes.g(date.fromisoformat(end), end, doc),
                package_types=[PackageType(t) for t in facts["package_types"].split(",")],
                actions=[AuthorityAction.APPROVE_SUBMITTAL],
            )
        )
    return result


def with_dispositions(records: PackageRecords, found: dict[str, Any]) -> list[Stamp]:
    stated = {
        f"{d['doc_id']}-stamp": Disposition(d["facts"]["disposition"])
        for d in found["documents"]
        if d["doc_type"] == "submittal" and d["facts"].get("disposition")
    }
    stamps: list[Stamp] = []
    for stamp in records.stamps:
        disposition = stated.get(stamp.doc_id)
        if disposition is not None:
            read = notes.g(disposition, disposition.value, stamp.doc_id)
            stamp = stamp.model_copy(update={"disposition": read})
        stamps.append(stamp)
    return stamps


def context(project: str, tag: str) -> RuleContext:
    found = scenario(project, tag)
    records = notes.records_for(project, found)
    records = records.model_copy(
        update={
            "stamps": with_dispositions(records, found),
            "delegations": delegations(found),
        }
    )
    return RuleContext(records=records, policy=notes.policy_for(project))


@pytest.mark.parametrize(("project", "tag"), scenarios())
def test_r4_and_r6_agree_with_their_specialists(project: str, tag: str) -> None:
    ctx = context(project, tag)
    controlling = resolve_controlling_records(ctx.records, ctx.policy)
    tracked = track_review_notes(ctx.records, controlling, ctx.policy)
    r4 = run_rule(ReviewNotesClosed(), ctx)
    assert overall(r4) is tracked.status, [r.detail for r in r4]
    assert "R4.notes_missing" not in {r.code for r in r4}  # every noted review has notes
    authority = check_authority(ctx.records, controlling, ctx.policy)
    r6 = run_rule(ApproverAuthorized(), ctx)
    assert overall(r6) is authority.approval_status, [r.detail for r in r6]
    for result in (*r4, *r6):
        assert result.status is RuleStatus.PASS or result.handoff is not None, result.code


@pytest.mark.parametrize(("project", "tag"), scenarios())
def test_r5_agrees_with_match_configuration(project: str, tag: str) -> None:
    found = scenario(project, tag)
    records = configuration.records_for(project, found)
    policy = configuration.make_policy(project_id=project)
    match = match_configuration(records, resolve_controlling_records(records, policy), policy)
    results = run_rule(ConfigurationMatches(), RuleContext(records=records, policy=policy))
    assert overall(results) is _OUTCOME[match.outcome]
    for result in results:
        assert result.status is RuleStatus.PASS or result.handoff is not None, result.code
    changed = {r.code for r in results} & {"R5.changed_after_approval"}
    if 1 in found["cases"]:
        # Adversarial case 1: a release-critical PO change after approval.
        assert changed
    else:
        assert overall(results) is RuleStatus.PASS
        assert not changed


@pytest.mark.parametrize(
    ("project", "tag", "expected", "code"),
    [
        ("ALPHA", "SWBD-1", RuleStatus.FAIL, "R4.note_open"),
        ("ALPHA", "GEN-1", RuleStatus.PASS, "R4.note_closed"),
        ("DELTA", "UPS-D106", RuleStatus.PASS, "R4.note_closed"),
        ("ALPHA", "SWGR-B", RuleStatus.FAIL, "R4.note_open"),
        ("DELTA", "ATS-D108", RuleStatus.FAIL, "R4.note_open"),
    ],
)
def test_r4_on_adversarial_note_cases(
    project: str, tag: str, expected: RuleStatus, code: str
) -> None:
    # Cases 3 (a blocking note kept open, or closed by an authorized email) and 6 (a
    # partial release cannot release the package while a configuration note is open).
    results = run_rule(ReviewNotesClosed(), context(project, tag))
    assert overall(results) is expected
    assert code in {r.code for r in results}


def test_r6_delta_gen_d105_delegation_expired_the_day_before() -> None:
    """Adversarial case 5."""
    results = run_rule(ApproverAuthorized(), context("DELTA", "GEN-D105"))
    assert [r.code for r in results] == ["R6.signer_not_authorized", "R6.role_missing"]
    assert "ended on 2026-06-16, 1 day before the signature on 2026-06-17" in results[0].detail


def test_r6_beta_generator_also_needs_the_project_manager() -> None:
    results = run_rule(ApproverAuthorized(), context("BETA", "GEN-B1"))
    failing = [r for r in results if r.status is RuleStatus.FAIL]
    assert [(r.code, r.subject) for r in failing] == [("R6.role_missing", "role.project_manager")]
    assert any(e.quote.startswith("approvals.required_roles_by_type") for e in failing[0].evidence)
