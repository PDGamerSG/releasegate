"""The release decision: the proof trace of R1 to R10 aggregated into one status (SPEC §6).

* ``blocked`` when any rule fails. Every failing rule is listed, not only the first.
* ``needs_human`` when no rule fails but any rule is unresolved, including a rule that
  no check is registered for.
* ``ready_partial`` when every rule passes and R9 passes only through a partial-release
  exception (``R9.partial_release``). The released scope is stated exactly.
* ``ready`` only when every rule R1 to R10 passes, and every passing result cites
  evidence.

Nothing defaults to ``ready``. :class:`Decision` re-checks these invariants when it is
built, so no code path can construct a ready decision that the trace does not support.
A ready or partially ready decision whose evidence-based confidence is below the
policy's ``confidence.min_decision_confidence`` is held for a person
(:func:`hold_for_confidence`).
"""

from __future__ import annotations

from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import DecisionStatus, EnvelopeStatus, RuleId, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy
from releasegate_rules.result import RuleResult
from releasegate_rules.trace import ProofTrace, TraceEntry

PARTIAL_RELEASE: Final = "R9.partial_release"
"""The R9 code for a pass that releases only part of the package."""
FLOOR_SETTING: Final = "confidence.min_decision_confidence"

_READY_STATES: Final = frozenset({DecisionStatus.READY, DecisionStatus.READY_PARTIAL})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReleasedScope(_Frozen):
    """What a partial release lets the supplier manufacture, as R9 found it."""

    scope: Annotated[str, Field(min_length=1)]
    """The released scope in the authorization's own words."""
    sections: str | None = None
    """The released sections, when the authorization numbers them."""
    detail: Annotated[str, Field(min_length=1)]
    evidence: Annotated[tuple[Evidence, ...], Field(min_length=1)]


class ConfidenceHold(_Frozen):
    """Why a decision that would be ready was held for a person."""

    would_be: DecisionStatus
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    floor: Annotated[float, Field(ge=0.0, le=1.0)]
    evidence: Evidence
    """The policy line that sets the floor."""


class Decision(_Frozen):
    """The status of one package and the rules behind it, in R1 to R10 order."""

    status: DecisionStatus
    failing: tuple[RuleId, ...] = ()
    unresolved: tuple[RuleId, ...] = ()
    passing: tuple[RuleId, ...] = ()
    released_scope: ReleasedScope | None = None
    hold: ConfidenceHold | None = None

    @model_validator(mode="after")
    def _status_follows_the_rules(self) -> Self:
        named = [*self.failing, *self.unresolved, *self.passing]
        if len(set(named)) != len(named):
            raise ValueError("a rule is listed under more than one status")
        if self.status is DecisionStatus.BLOCKED:
            if not self.failing:
                raise ValueError("blocked needs at least one failing rule")
        elif self.failing:
            raise ValueError(f"{self.status.value} cannot have failing rules")
        if self.status is DecisionStatus.NEEDS_HUMAN and not (self.unresolved or self.hold):
            raise ValueError("needs_human needs an unresolved rule or a confidence hold")
        if self.status in _READY_STATES:
            if self.unresolved or set(self.passing) != set(RuleId):
                raise ValueError(f"{self.status.value} needs every rule R1 to R10 to pass")
            if self.hold is not None:
                raise ValueError("a held decision is not ready")
        if (self.status is DecisionStatus.READY_PARTIAL) != (self.released_scope is not None):
            raise ValueError("ready_partial, and only ready_partial, states a released scope")
        if self.hold is not None and self.status is not DecisionStatus.NEEDS_HUMAN:
            raise ValueError("a confidence hold makes the decision needs_human")
        return self

    @property
    def envelope_status(self) -> EnvelopeStatus:
        return EnvelopeStatus.from_decision(self.status)


def _passes_with_evidence(entry: TraceEntry) -> bool:
    return all(r.status is RuleStatus.PASS and bool(r.evidence) for r in entry.results)


def _partial_release(entry: TraceEntry) -> RuleResult | None:
    return next((r for r in entry.results if r.code == PARTIAL_RELEASE), None)


def released_scope(result: RuleResult) -> ReleasedScope:
    """The scope an ``R9.partial_release`` result releases, from its inputs."""
    scope = result.inputs.get("scope", "").strip() or result.detail
    sections = result.inputs.get("sections", "").strip() or None
    return ReleasedScope(
        scope=scope, sections=sections, detail=result.detail, evidence=result.evidence
    )


def decide(trace: ProofTrace) -> Decision:
    """Aggregate the proof trace into the release decision (SPEC §6)."""
    failing = tuple(trace.rules_with(RuleStatus.FAIL))
    unresolved = tuple(trace.rules_with(RuleStatus.UNRESOLVED))
    passing = tuple(trace.rules_with(RuleStatus.PASS))
    if failing:
        status = DecisionStatus.BLOCKED
        return Decision(status=status, failing=failing, unresolved=unresolved, passing=passing)
    if unresolved:
        status = DecisionStatus.NEEDS_HUMAN
        return Decision(status=status, unresolved=unresolved, passing=passing)
    if not all(_passes_with_evidence(entry) for entry in trace.entries):
        # Unreachable: a passing result without evidence cannot be built. Refuse anyway.
        raise ValueError("every rule passes, but not every result cites evidence")
    partial = _partial_release(trace.entry(RuleId.R9))
    if partial is not None:
        return Decision(
            status=DecisionStatus.READY_PARTIAL,
            passing=passing,
            released_scope=released_scope(partial),
        )
    return Decision(status=DecisionStatus.READY, passing=passing)


def hold_for_confidence(decision: Decision, confidence: float, policy: Policy) -> Decision:
    """Hold a ready decision for a person when confidence is below the policy floor.

    Blocked and needs_human decisions are returned unchanged: low confidence never
    makes a package less safe to hold.
    """
    floor = policy.confidence.min_decision_confidence
    if decision.status not in _READY_STATES or confidence >= floor:
        return decision
    return Decision(
        status=DecisionStatus.NEEDS_HUMAN,
        passing=decision.passing,
        hold=ConfidenceHold(
            would_be=decision.status,
            confidence=confidence,
            floor=floor,
            evidence=policy.cite(FLOOR_SETTING, f"{FLOOR_SETTING}: {floor}"),
        ),
    )


__all__ = [
    "FLOOR_SETTING",
    "PARTIAL_RELEASE",
    "ConfidenceHold",
    "Decision",
    "ReleasedScope",
    "decide",
    "hold_for_confidence",
    "released_scope",
]
