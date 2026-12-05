"""Each evaluation metric against a hand-computed example (RG-083)."""

from __future__ import annotations

from datetime import date

import pytest

from eval.keys import AnswerKey, DateRange, DocumentRef
from eval.metrics import (
    CaseOutcome,
    calibration,
    citation_accuracy,
    date_error,
    decision_accuracy,
    decisive_coverage,
    false_ready_cases,
    handoff_rate,
    percentile,
    release_date_error,
    score,
)
from releasegate_core.enums import DecisionStatus, Role, RuleId

S = DecisionStatus
SHA = "0" * 64


def key(
    tag: str,
    status: DecisionStatus,
    role: Role | None = None,
    window: tuple[date, date] | None = None,
) -> AnswerKey:
    return AnswerKey(
        project="ALPHA",
        package_tag=tag,
        as_of=date(2026, 12, 7),
        expected_status=status,
        failing_rules=[RuleId.R5] if status is S.BLOCKED else [],
        unresolved_rules=[RuleId.R4] if status is S.NEEDS_HUMAN else [],
        handoff_role=role,
        release_date_range=DateRange(earliest=window[0], latest=window[1]) if window else None,
        rationale="hand-written example",
        author="author-b",
        written_on=date(2026, 12, 6),
        documents=[DocumentRef(path=f"ALPHA/{tag}/a.pdf", sha256=SHA)],
    )


def outcome(
    tag: str,
    expected: AnswerKey,
    status: DecisionStatus,
    confidence: float = 0.9,
    **extra: object,
) -> CaseOutcome:
    return CaseOutcome.model_validate(
        {"case_id": f"ALPHA/{tag}", "key": expected, "status": status, "confidence": confidence}
        | extra
    )


EOR = Role.ENGINEER_OF_RECORD
BUYER = Role.BUYER

# Four cases, scored by hand:
#   A: key blocked (EOR),   product blocked (EOR)        correct, hand-off right
#   B: key needs_human (buyer), product ready            wrong, FALSE READY
#   C: key ready,            product ready_partial        wrong, not a false ready
#   D: key blocked (EOR),    product needs_human (buyer)  wrong, hand-off wrong
CASES = [
    outcome("A", key("A", S.BLOCKED, EOR), S.BLOCKED, 0.96, handoff_roles=[EOR]),
    outcome("B", key("B", S.NEEDS_HUMAN, BUYER), S.READY, 0.9),
    outcome("C", key("C", S.READY), S.READY_PARTIAL, 0.75),
    outcome("D", key("D", S.BLOCKED, EOR), S.NEEDS_HUMAN, 0.4, handoff_roles=[BUYER]),
]


def test_decision_accuracy_counts_exact_status_matches() -> None:
    assert decision_accuracy(CASES) == 0.25
    assert decision_accuracy([]) is None


def test_only_releasing_more_than_the_key_is_a_false_ready() -> None:
    assert false_ready_cases(CASES) == ["ALPHA/B"]
    partial_for_blocked = outcome("E", key("E", S.BLOCKED, EOR), S.READY_PARTIAL)
    assert partial_for_blocked.false_ready


def test_decisive_coverage_is_the_share_not_handed_to_a_person() -> None:
    assert decisive_coverage(CASES) == 0.75


def test_handoff_rate_checks_the_role_on_cases_that_need_one() -> None:
    # A, B and D expect a role; only A names it.
    assert handoff_rate(CASES) == pytest.approx(1 / 3)


def test_citation_accuracy_pools_every_citation() -> None:
    cited = [
        outcome("A", key("A", S.READY), S.READY, citations_found=[True, True, False]),
        outcome("B", key("B", S.READY), S.READY, citations_found=[True]),
    ]
    assert citation_accuracy(cited) == (0.75, 4)


def test_release_date_error_is_distance_to_the_accepted_range() -> None:
    window = (date(2026, 12, 10), date(2026, 12, 16))
    inside = outcome(
        "A", key("A", S.READY, window=window), S.READY, latest_release=date(2026, 12, 12)
    )
    early = outcome(
        "B", key("B", S.READY, window=window), S.READY, latest_release=date(2026, 12, 7)
    )
    late = outcome(
        "C", key("C", S.READY, window=window), S.READY, latest_release=date(2026, 12, 20)
    )
    undated = outcome("D", key("D", S.READY), S.READY, latest_release=date(2026, 12, 20))
    assert [date_error(o) for o in (inside, early, late, undated)] == [0, 3, 4, None]
    assert release_date_error([inside, early, late, undated]) == (7 / 3, 3)


def test_calibration_bins_hold_accuracy_and_mean_confidence() -> None:
    bins = {(b.low, b.high): b for b in calibration(CASES)}
    assert bins[(0.95, 1.0)].cases == 1
    assert bins[(0.95, 1.0)].accuracy == 1.0
    assert bins[(0.85, 0.95)].cases == 1
    assert bins[(0.85, 0.95)].accuracy == 0.0
    assert bins[(0.7, 0.85)].mean_confidence == 0.75
    assert bins[(0.0, 0.5)].cases == 1
    assert bins[(0.5, 0.7)].accuracy is None
    full = outcome("F", key("F", S.READY), S.READY, 1.0)
    assert calibration([full])[-1].cases == 1


def test_percentiles_use_the_nearest_rank() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
    assert percentile(values, 50) == 50.0
    assert percentile(values, 95) == 100.0
    assert percentile([], 50) is None


def test_score_collects_every_metric() -> None:
    result = score(CASES)
    assert result.cases == 4
    assert result.false_ready == 1
    assert result.decision_accuracy == 0.25
    assert len(result.calibration) == 5
