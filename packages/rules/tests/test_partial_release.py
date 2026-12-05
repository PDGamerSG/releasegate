"""A valid partial release covers only review-incomplete failures, within its scope."""

from __future__ import annotations

import pytest

from releasegate_core.enums import DecisionStatus, RuleId, RuleStatus
from releasegate_rules.decision import decide
from releasegate_rules.partial import COVERED_CODE, apply_partial_release, note_sections
from releasegate_rules.result import RuleResult

from .conftest import cite
from .traces import partial_release, result, trace_of


def _fail(rule: RuleId, code: str, quote: str = "evidence") -> RuleResult:
    return result(rule, RuleStatus.FAIL, code=code, evidence=[cite(quote)])


def _review_failures(note: str = "Revise sections 3 to 5.") -> dict[RuleId, list[RuleResult]]:
    return {
        RuleId.R2: [_fail(RuleId.R2, "superseded_without_review", "Rev B")],
        RuleId.R3: [_fail(RuleId.R3, "revise_and_resubmit", "REVISE AND RESUBMIT")],
        RuleId.R4: [_fail(RuleId.R4, "note_open", note)],
        RuleId.R9: [partial_release("sections 1-2", "1,2")],
    }


def test_review_failures_outside_the_released_sections_pass_within_the_scope() -> None:
    trace = apply_partial_release(trace_of(extra=_review_failures()))
    for rule in (RuleId.R2, RuleId.R3, RuleId.R4):
        (covered,) = trace.entry(rule).results
        assert covered.status is RuleStatus.PASS
        assert covered.code == f"{rule.value}.{COVERED_CODE}"
        assert covered.inputs["released_scope"] == "sections 1-2"
        assert covered.evidence[-1].quote == "sections 1-2"  # the authorization is cited
    assert trace.entry(RuleId.R2).results[0].inputs["covered_code"] == (
        "R2.superseded_without_review"
    )
    decision = decide(trace)
    assert decision.status is DecisionStatus.READY_PARTIAL
    assert decision.released_scope is not None
    assert decision.released_scope.sections == "1,2"


@pytest.mark.parametrize(
    "note",
    [
        "Revise sections 2 to 4.",  # overlaps the released sections
        "The tie breaker does not match the one-line diagram.",  # names no section
    ],
)
def test_an_open_note_that_may_touch_the_released_scope_still_blocks(note: str) -> None:
    trace = apply_partial_release(trace_of(extra=_review_failures(note)))
    assert trace.entry(RuleId.R4).status is RuleStatus.FAIL
    assert decide(trace).status is DecisionStatus.BLOCKED


def test_a_release_of_named_components_does_not_cover_an_open_note() -> None:
    extra = _review_failures()
    extra[RuleId.R9] = [partial_release("power modules and battery cabinets", "")]
    trace = apply_partial_release(trace_of(extra=extra))
    assert trace.entry(RuleId.R4).status is RuleStatus.FAIL
    assert trace.entry(RuleId.R3).status is RuleStatus.PASS


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        (RuleId.R3, "rejected"),
        (RuleId.R5, "attribute_mismatch"),
        (RuleId.R6, "not_authorized"),
        (RuleId.R7, "later_addendum"),
        (RuleId.R8, "price_missing"),
    ],
)
def test_other_failures_are_never_covered(rule: RuleId, code: str) -> None:
    trace = apply_partial_release(
        trace_of(extra={rule: [_fail(rule, code)], RuleId.R9: [partial_release()]})
    )
    assert trace.entry(rule).status is RuleStatus.FAIL
    assert decide(trace).status is DecisionStatus.BLOCKED


def test_unresolved_results_are_never_covered() -> None:
    trace = apply_partial_release(
        trace_of({RuleId.R2: RuleStatus.UNRESOLVED}, extra={RuleId.R9: [partial_release()]})
    )
    assert trace.entry(RuleId.R2).status is RuleStatus.UNRESOLVED
    assert decide(trace).status is DecisionStatus.NEEDS_HUMAN


@pytest.mark.parametrize(
    "r9",
    [
        [result(RuleId.R9, RuleStatus.PASS, code="not_requested")],
        [result(RuleId.R9, RuleStatus.FAIL, code="expired")],
        [partial_release(), result(RuleId.R9, RuleStatus.FAIL, code="out_of_scope")],
        [partial_release(), partial_release("sections 3-4", "3,4")],
    ],
)
def test_nothing_is_covered_without_exactly_one_valid_partial_release(
    r9: list[RuleResult],
) -> None:
    extra = _review_failures()
    extra[RuleId.R9] = r9
    trace = trace_of(extra=extra)
    assert apply_partial_release(trace) == trace


def test_note_sections_reads_ranges_and_pairs() -> None:
    note = result(
        RuleId.R4,
        RuleStatus.FAIL,
        code="note_open",
        evidence=[cite("Revise sections 3 to 5 and section 7.")],
    )
    assert note_sections(note) == {3, 4, 5, 7}
