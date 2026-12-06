"""Hand-offs for failing and unresolved rules: role, reason, evidence needed, question."""

from __future__ import annotations

from datetime import date

import pytest

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_rules.decision import decide, hold_for_confidence
from releasegate_rules.handoffs import (
    CONFIDENCE_RULE,
    DEFAULT_OWNERS,
    build_handoffs,
    confidence_handoff,
    handoff_for,
    where,
)
from releasegate_rules.registry import RuleRegistry

from .conftest import cite, make_context, make_policy
from .test_registry import Behaviour, Scripted
from .traces import HINT, result, trace_of

PACKAGE = "SWGR-A"


def test_a_rule_hint_becomes_the_hand_off() -> None:
    failing = result(RuleId.R5, RuleStatus.FAIL, handoff=HINT)
    handoff = handoff_for(failing, package_id=PACKAGE, due_date=date(2026, 12, 18))
    assert handoff.role is Role.ENGINEER_OF_RECORD
    assert (handoff.reason, handoff.evidence_needed) == (HINT.reason, HINT.evidence_needed)
    assert handoff.question == HINT.question
    assert (handoff.rule, handoff.due_date) == ("R5", date(2026, 12, 18))


def test_a_hint_without_a_question_gets_the_rule_question() -> None:
    hint = HINT.model_copy(update={"question": None})
    failing = result(
        RuleId.R2, RuleStatus.FAIL, handoff=hint, inputs={"submittal_number": "26 23 00-003"}
    )
    handoff = handoff_for(failing, package_id=PACKAGE)
    assert (handoff.role, handoff.reason) == (hint.role, hint.reason)
    assert handoff.question == (
        "Controlling submittal revision identified: Which revision of 26 23 00-003 was last "
        "reviewed for SWGR-A?"
    )


@pytest.mark.parametrize("rule", list(RuleId))
def test_every_rule_has_a_default_owner_with_filled_templates(rule: RuleId) -> None:
    bare = result(rule, RuleStatus.UNRESOLVED, code="not_registered", detail="not evaluated")
    handoff = handoff_for(bare, package_id=PACKAGE)
    assert handoff.role is DEFAULT_OWNERS[rule].role
    assert handoff.reason == "not evaluated"
    assert handoff.rule == rule.value
    assert handoff.question is not None
    for text in (handoff.evidence_needed, handoff.question):
        assert "{" not in text
        assert "}" not in text


def test_templates_are_filled_from_the_result_inputs() -> None:
    bare = result(
        RuleId.R3,
        RuleStatus.UNRESOLVED,
        inputs={"submittal_number": "26 23 00-003", "reviewed_revision": "B"},
    )
    handoff = handoff_for(bare, package_id=PACKAGE)
    assert "revision B of 26 23 00-003" in handoff.evidence_needed
    assert handoff.question == (
        "Disposition permits fabrication: Which disposition applies to revision B of 26 23 00-003?"
    )


def test_missing_inputs_fall_back_to_plain_words() -> None:
    handoff = handoff_for(result(RuleId.R1, RuleStatus.UNRESOLVED), package_id=PACKAGE)
    assert handoff.evidence_needed == (
        "The executed latest revision of the purchase order, with its signature page."
    )
    assert "for SWGR-A?" in (handoff.question or "")


def test_a_passing_result_has_no_hand_off() -> None:
    with pytest.raises(ValueError, match="nobody to hand off to"):
        handoff_for(result(RuleId.R1, RuleStatus.PASS), package_id=PACKAGE)


def test_failing_rules_come_first_then_unresolved_in_rule_order() -> None:
    trace = trace_of(
        {
            RuleId.R2: RuleStatus.UNRESOLVED,
            RuleId.R6: RuleStatus.FAIL,
            RuleId.R4: RuleStatus.UNRESOLVED,
            RuleId.R3: RuleStatus.FAIL,
        }
    )
    handoffs = build_handoffs(trace, decide(trace), package_id=PACKAGE)
    assert [h.rule for h in handoffs] == ["R3", "R6", "R2", "R4"]


def test_identical_requests_are_merged() -> None:
    same = [result(RuleId.R5, RuleStatus.FAIL, handoff=HINT, code=f"c{i}") for i in range(3)]
    trace = trace_of(extra={RuleId.R5: same})
    handoffs = build_handoffs(trace, decide(trace), package_id=PACKAGE)
    assert len(handoffs) == 1


def test_a_ready_decision_needs_no_hand_off() -> None:
    trace = trace_of()
    assert build_handoffs(trace, decide(trace), package_id=PACKAGE) == []


def test_every_blocked_and_needs_human_decision_names_a_role() -> None:
    for chosen in (Behaviour.FAIL, Behaviour.UNRESOLVED, Behaviour.RAISE, Behaviour.MISSING):
        behaviours = dict.fromkeys(RuleId, Behaviour.PASS)
        behaviours[RuleId.R7] = chosen
        registry = RuleRegistry(
            Scripted(rule, b) for rule, b in behaviours.items() if b is not Behaviour.MISSING
        )
        trace = registry.evaluate(make_context())
        handoffs = build_handoffs(trace, decide(trace), package_id=PACKAGE)
        assert [h.rule for h in handoffs] == ["R7"]
        assert handoffs[0].role is Role.PROJECT_ENGINEER
        assert handoffs[0].evidence_needed


def test_a_held_decision_asks_for_the_weakest_citation() -> None:
    trace = trace_of()
    policy = make_policy(confidence={"min_decision_confidence": 0.9})
    held = hold_for_confidence(decide(trace), 0.62, policy)
    assert held.hold is not None
    weakest = cite("65 kAIC", doc_id="sub-swgr-a-b", page=4)
    handoff = confidence_handoff(held.hold, weakest, package_id=PACKAGE)
    assert handoff.role is Role.DOCUMENT_CONTROLLER
    assert handoff.rule == CONFIDENCE_RULE
    assert "0.62" in handoff.reason
    assert "0.90" in handoff.reason
    assert "sub-swgr-a-b page 4" in handoff.evidence_needed
    assert handoff.question == 'Does sub-swgr-a-b page 4 read "65 kAIC"?'
    fallback = confidence_handoff(held.hold, None, package_id=PACKAGE)
    assert "SWGR-A" in fallback.evidence_needed


def test_where_names_page_row_or_locator() -> None:
    page = cite("x", doc_id="po", page=2)
    row = page.model_copy(update={"page": None, "row": 7, "sheet": "PD log"})
    body = page.model_copy(update={"page": None, "locator": "body"})
    assert [where(page), where(row), where(body)] == [
        "po page 2",
        "po sheet PD log row 7",
        "po (body)",
    ]
