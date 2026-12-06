"""Aggregating the proof trace into blocked, needs_human, ready_partial or ready."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from releasegate_core.enums import DecisionStatus, EnvelopeStatus, EvidenceKind, RuleId, RuleStatus
from releasegate_rules.decision import (
    Decision,
    decide,
    hold_for_confidence,
)

from .conftest import make_policy
from .traces import partial_release, result, trace_of

ALL = tuple(RuleId)


def test_every_rule_passing_is_ready() -> None:
    decision = decide(trace_of())
    assert decision.status is DecisionStatus.READY
    assert decision.envelope_status is EnvelopeStatus.READY
    assert decision.passing == ALL
    assert decision.released_scope is None


def test_any_failure_blocks_and_every_failing_rule_is_listed() -> None:
    trace = trace_of(
        {RuleId.R3: RuleStatus.FAIL, RuleId.R5: RuleStatus.FAIL, RuleId.R7: RuleStatus.UNRESOLVED}
    )
    decision = decide(trace)
    assert decision.status is DecisionStatus.BLOCKED
    assert decision.failing == (RuleId.R3, RuleId.R5)
    assert decision.unresolved == (RuleId.R7,)
    assert RuleId.R3 not in decision.passing


def test_a_failure_wins_over_unresolved_rules() -> None:
    statuses = dict.fromkeys(ALL, RuleStatus.UNRESOLVED)
    statuses[RuleId.R10] = RuleStatus.FAIL
    assert decide(trace_of(statuses)).status is DecisionStatus.BLOCKED


def test_one_failing_result_fails_its_rule() -> None:
    trace = trace_of({RuleId.R5: [RuleStatus.PASS, RuleStatus.FAIL, RuleStatus.PASS]})
    assert decide(trace).failing == (RuleId.R5,)


def test_unresolved_without_failure_needs_a_human() -> None:
    trace = trace_of(
        {RuleId.R4: RuleStatus.UNRESOLVED, RuleId.R6: [RuleStatus.PASS, RuleStatus.UNRESOLVED]}
    )
    decision = decide(trace)
    assert decision.status is DecisionStatus.NEEDS_HUMAN
    assert decision.unresolved == (RuleId.R4, RuleId.R6)
    assert decision.failing == ()


def test_partial_release_is_ready_partial_with_the_exact_scope() -> None:
    trace = trace_of(extra={RuleId.R9: [partial_release("Sections 1 and 2 only", "1,2")]})
    decision = decide(trace)
    assert decision.status is DecisionStatus.READY_PARTIAL
    scope = decision.released_scope
    assert scope is not None
    assert (scope.scope, scope.sections) == ("Sections 1 and 2 only", "1,2")
    assert scope.evidence[0].quote == "Sections 1 and 2 only"


def test_partial_release_with_a_failing_rule_is_still_blocked() -> None:
    trace = trace_of({RuleId.R5: RuleStatus.FAIL}, extra={RuleId.R9: [partial_release()]})
    decision = decide(trace)
    assert decision.status is DecisionStatus.BLOCKED
    assert decision.released_scope is None


def test_r9_not_requested_is_a_full_release() -> None:
    not_requested = result(RuleId.R9, RuleStatus.PASS, code="not_requested")
    assert decide(trace_of(extra={RuleId.R9: [not_requested]})).status is DecisionStatus.READY


def test_a_partial_release_without_a_scope_input_states_its_detail() -> None:
    bare = result(
        RuleId.R9, RuleStatus.PASS, code="partial_release", detail="Only the main section."
    )
    scope = decide(trace_of(extra={RuleId.R9: [bare]})).released_scope
    assert scope is not None
    assert (scope.scope, scope.sections) == ("Only the main section.", None)


@pytest.mark.parametrize(
    "fields",
    [
        {"status": DecisionStatus.READY, "passing": ALL[:-1]},
        {"status": DecisionStatus.READY, "passing": ALL[:-1], "unresolved": (RuleId.R10,)},
        {"status": DecisionStatus.READY},
        {"status": DecisionStatus.BLOCKED, "passing": ALL},
        {"status": DecisionStatus.NEEDS_HUMAN, "passing": ALL},
        {"status": DecisionStatus.READY, "failing": (RuleId.R1,), "passing": ALL[1:]},
        {"status": DecisionStatus.READY_PARTIAL, "passing": ALL},
        {"status": DecisionStatus.READY, "passing": (*ALL, RuleId.R1)},
    ],
)
def test_a_decision_the_rules_do_not_support_cannot_be_built(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Decision.model_validate(fields)


@pytest.mark.parametrize("partial", [False, True])
def test_ready_below_the_policy_floor_is_held_for_a_person(partial: bool) -> None:
    extra = {RuleId.R9: [partial_release()]} if partial else None
    decision = decide(trace_of(extra=extra))
    policy = make_policy(confidence={"min_decision_confidence": 0.7})
    held = hold_for_confidence(decision, 0.69, policy)
    assert held.status is DecisionStatus.NEEDS_HUMAN
    assert held.hold is not None
    assert held.hold.would_be is decision.status
    assert (held.hold.confidence, held.hold.floor) == (0.69, 0.7)
    assert held.hold.evidence.kind is EvidenceKind.POLICY
    assert "confidence.min_decision_confidence" in (held.hold.evidence.source or "")
    assert held.released_scope is None


def test_ready_at_the_floor_is_not_held() -> None:
    decision = decide(trace_of())
    policy = make_policy(confidence={"min_decision_confidence": 0.7})
    assert hold_for_confidence(decision, 0.7, policy) == decision


@pytest.mark.parametrize("status", [RuleStatus.FAIL, RuleStatus.UNRESOLVED])
def test_low_confidence_never_changes_a_decision_that_is_not_ready(status: RuleStatus) -> None:
    decision = decide(trace_of({RuleId.R2: status}))
    assert hold_for_confidence(decision, 0.0, make_policy()) == decision
