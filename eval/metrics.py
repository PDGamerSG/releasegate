"""Evaluation metrics (SPEC §18): what a run scores against the frozen answer keys.

Every metric takes :class:`CaseOutcome` values, one per scored case: the answer key, the
status and hand-off the product returned, its confidence, the latest release date it
computed, whether each of its citations was found in the cited region, and the run's
cost and wall time. The runner builds the outcomes from the real envelopes; these
functions only count, so each one is checked against a hand-computed example.

A *false ready* is the safety metric: the product released (``ready``, or
``ready_partial``) when the key does not. ``ready_partial`` where the key says ``ready``
is a miss but not a false ready, because it releases less than the key allows.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from eval.keys import HANDOFF_STATUSES, AnswerKey
from releasegate_core.enums import DecisionStatus, Role

RELEASING = frozenset({DecisionStatus.READY, DecisionStatus.READY_PARTIAL})

CONFIDENCE_BINS: tuple[float, ...] = (0.0, 0.5, 0.7, 0.85, 0.95, 1.0)
"""Bin edges for calibration. The last bin includes 1.0."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CaseOutcome(_Model):
    """What the product returned for one case, beside the key it is scored against."""

    case_id: str
    key: AnswerKey
    status: DecisionStatus
    handoff_roles: list[Role] = Field(default_factory=list[Role])
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    latest_release: date | None = None
    citations_found: list[bool] = Field(default_factory=list[bool])
    """One entry per document citation: was the quote found in the cited region."""
    cost_usd: Annotated[float, Field(ge=0.0)] = 0.0
    latency_ms: Annotated[float, Field(ge=0.0)] = 0.0

    @property
    def correct(self) -> bool:
        return self.status == self.key.expected_status

    @property
    def false_ready(self) -> bool:
        if self.status not in RELEASING:
            return False
        if self.status is DecisionStatus.READY:
            return self.key.expected_status is not DecisionStatus.READY
        return self.key.expected_status not in RELEASING


class CalibrationBin(_Model):
    low: float
    high: float
    cases: int
    accuracy: float | None
    mean_confidence: float | None


class Metrics(_Model):
    cases: int
    decision_accuracy: float | None
    false_ready: int
    false_ready_cases: list[str]
    decisive_coverage: float | None
    handoff_rate: float | None
    citation_accuracy: float | None
    citations_checked: int
    release_date_error_days: float | None
    release_dates_scored: int
    calibration: list[CalibrationBin]
    cost_usd_p50: float | None
    cost_usd_p95: float | None
    latency_ms_p50: float | None
    latency_ms_p95: float | None


def _share(hits: int, total: int) -> float | None:
    return hits / total if total else None


def decision_accuracy(outcomes: Sequence[CaseOutcome]) -> float | None:
    return _share(sum(o.correct for o in outcomes), len(outcomes))


def false_ready_cases(outcomes: Sequence[CaseOutcome]) -> list[str]:
    return [o.case_id for o in outcomes if o.false_ready]


def decisive_coverage(outcomes: Sequence[CaseOutcome]) -> float | None:
    """Share of cases the product decided without asking a person."""
    decided = sum(o.status is not DecisionStatus.NEEDS_HUMAN for o in outcomes)
    return _share(decided, len(outcomes))


def handoff_rate(outcomes: Sequence[CaseOutcome]) -> float | None:
    """Of the cases whose key names a role, the share where the product asked that role."""
    expected = [
        o for o in outcomes if o.key.expected_status in HANDOFF_STATUSES and o.key.handoff_role
    ]
    return _share(sum(o.key.handoff_role in o.handoff_roles for o in expected), len(expected))


def citation_accuracy(outcomes: Sequence[CaseOutcome]) -> tuple[float | None, int]:
    checks = [found for o in outcomes for found in o.citations_found]
    return _share(sum(checks), len(checks)), len(checks)


def date_error(outcome: CaseOutcome) -> int | None:
    """Days between the product's latest release date and the key's accepted range."""
    accepted = outcome.key.release_date_range
    if accepted is None or outcome.latest_release is None:
        return None
    day = outcome.latest_release
    if accepted.contains(day):
        return 0
    edge = accepted.earliest if day < accepted.earliest else accepted.latest
    return abs((day - edge).days)


def release_date_error(outcomes: Sequence[CaseOutcome]) -> tuple[float | None, int]:
    """Mean error in days over the cases where both sides give a date."""
    errors = [e for e in (date_error(o) for o in outcomes) if e is not None]
    return (sum(errors) / len(errors) if errors else None), len(errors)


def calibration(
    outcomes: Sequence[CaseOutcome], edges: Sequence[float] = CONFIDENCE_BINS
) -> list[CalibrationBin]:
    bins: list[CalibrationBin] = []
    for i, (low, high) in enumerate(itertools.pairwise(edges)):
        last = i == len(edges) - 2
        inside = [
            o for o in outcomes if low <= o.confidence < high or (last and o.confidence == high)
        ]
        bins.append(
            CalibrationBin(
                low=low,
                high=high,
                cases=len(inside),
                accuracy=_share(sum(o.correct for o in inside), len(inside)),
                mean_confidence=(sum(o.confidence for o in inside) / len(inside))
                if inside
                else None,
            )
        )
    return bins


def percentile(values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile, ``q`` in (0, 100]."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def score(outcomes: Sequence[CaseOutcome]) -> Metrics:
    citations, checked = citation_accuracy(outcomes)
    error, dated = release_date_error(outcomes)
    costs = [o.cost_usd for o in outcomes]
    latencies = [o.latency_ms for o in outcomes]
    false = false_ready_cases(outcomes)
    return Metrics(
        cases=len(outcomes),
        decision_accuracy=decision_accuracy(outcomes),
        false_ready=len(false),
        false_ready_cases=false,
        decisive_coverage=decisive_coverage(outcomes),
        handoff_rate=handoff_rate(outcomes),
        citation_accuracy=citations,
        citations_checked=checked,
        release_date_error_days=error,
        release_dates_scored=dated,
        calibration=calibration(outcomes),
        cost_usd_p50=percentile(costs, 50),
        cost_usd_p95=percentile(costs, 95),
        latency_ms_p50=percentile(latencies, 50),
        latency_ms_p95=percentile(latencies, 95),
    )
