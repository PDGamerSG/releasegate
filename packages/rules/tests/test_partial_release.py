"""A valid partial release covers only review-incomplete failures, within its scope."""

from __future__ import annotations

import pytest

from releasegate_core.enums import DecisionStatus, RuleId, RuleStatus
from releasegate_rules.decision import decide
from releasegate_rules.partial import COVERED_CODE, apply_partial_release, note_sections
from releasegate_rules.result import RuleResult

from .conftest import cite
from .traces import partial_release, result, trace_of

REVIEW = {"submittal_number": "26 23 00-001", "reviewed_revision": "A"}


def _fail(rule: RuleId, code: str, quote: str = "evidence") -> RuleResult:
    return result(rule, RuleStatus.FAIL, code=code, evidence=[cite(quote)], inputs=REVIEW)


def _review_failures(
    note: str = "Revise sections 3 to 5.", disposition: str = "revise_and_resubmit"
) -> dict[RuleId, list[RuleResult]]:
    r3 = (
        _fail(RuleId.R3, disposition, "REVISE AND RESUBMIT")
        if disposition != "permits"
        else result(RuleId.R3, RuleStatus.PASS, code="permits", inputs=REVIEW)
    )
    return {
        RuleId.R2: [_fail(RuleId.R2, "superseded_without_review", "Rev B")],
        RuleId.R3: [r3],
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


def test_an_open_note_naming_released_sections_still_blocks() -> None:
    trace = apply_partial_release(trace_of(extra=_review_failures("Revise sections 2 to 4.")))
    assert trace.entry(RuleId.R4).status is RuleStatus.FAIL
    assert decide(trace).status is DecisionStatus.BLOCKED


def test_a_resubmission_note_naming_no_section_passes_within_the_scope() -> None:
    note = "The tie breaker does not match the one-line diagram."
    trace = apply_partial_release(trace_of(extra=_review_failures(note)))
    (covered,) = trace.entry(RuleId.R4).results
    assert covered.status is RuleStatus.PASS
    assert "returned for resubmission" in covered.detail
    assert decide(trace).status is DecisionStatus.READY_PARTIAL


def test_a_note_on_an_approved_revision_naming_no_section_still_blocks() -> None:
    note = "The tie breaker does not match the one-line diagram."
    trace = apply_partial_release(trace_of(extra=_review_failures(note, disposition="permits")))
    assert trace.entry(RuleId.R4).status is RuleStatus.FAIL
    assert decide(trace).status is DecisionStatus.BLOCKED


@pytest.mark.parametrize(
    ("scope", "note", "covered"),
    [
        ("core and coil assembly", "Controls interface does not match. Revise.", True),
        ("power modules and battery cabinets", "The bypass cabinet arrangement differs.", True),
        ("power modules and battery cabinets", "Battery cabinet arrangement differs.", False),
        ("battery cabinets", "Cabinet ventilation is inadequate.", False),
        ("battery cabinets", "The cabinet arrangement differs.", False),
        ("battery cabinets", "Provide a cabinet heater.", False),
        ("battery cabinets", "Replace cabinet doors with louvred doors.", False),
        ("power modules", "The power module ratings are wrong.", False),
        ("power modules and battery cabinets", "Revise sections 3 to 5.", False),
    ],
)
def test_a_component_release_covers_a_resubmission_note_that_names_none_of_it(
    scope: str, note: str, covered: bool
) -> None:
    extra = _review_failures(note)
    extra[RuleId.R9] = [partial_release(scope, "")]
    trace = apply_partial_release(trace_of(extra=extra))
    expected = RuleStatus.PASS if covered else RuleStatus.FAIL
    assert trace.entry(RuleId.R4).status is expected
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
