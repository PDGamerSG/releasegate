"""Property tests: no combination of rule outcomes yields ready unless every rule passes.

Each property runs 10,000 generated examples (BACKLOG RG-052). A false ``ready`` is the
worst error the product can make, so these run on every CI build.
"""

from __future__ import annotations

from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from releasegate_core.enums import DecisionStatus, RuleId, RuleStatus
from releasegate_rules.decision import decide, hold_for_confidence
from releasegate_rules.registry import RuleRegistry

from .conftest import make_context, make_policy
from .test_registry import Behaviour, Scripted
from .traces import partial_release, trace_of

EXAMPLES = 10_000
READY = frozenset({DecisionStatus.READY, DecisionStatus.READY_PARTIAL})

outcomes = st.fixed_dictionaries(
    {rule: st.lists(st.sampled_from(RuleStatus), min_size=1, max_size=3) for rule in RuleId}
)
behaviours = st.fixed_dictionaries({rule: st.sampled_from(Behaviour) for rule in RuleId})
unit = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)


@settings(max_examples=EXAMPLES, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(outcomes, st.booleans(), unit, unit)
@example({rule: [RuleStatus.PASS] for rule in RuleId}, False, 0.9, 0.6)
@example({rule: [RuleStatus.PASS] for rule in RuleId}, True, 0.5, 0.6)
def test_ready_only_when_every_result_of_every_rule_passes(
    statuses: dict[RuleId, list[RuleStatus]], partial: bool, confidence: float, floor: float
) -> None:
    extra = {RuleId.R9: [partial_release()]} if partial else None
    if partial:
        statuses[RuleId.R9] = [RuleStatus.PASS]
    trace = trace_of(statuses, extra=extra)
    decision = decide(trace)
    every = [status for sequence in statuses.values() for status in sequence]

    if RuleStatus.FAIL in every:
        assert decision.status is DecisionStatus.BLOCKED
        assert set(decision.failing) == {r for r, s in statuses.items() if RuleStatus.FAIL in s}
    elif RuleStatus.UNRESOLVED in every:
        assert decision.status is DecisionStatus.NEEDS_HUMAN
    else:
        assert decision.status is (
            DecisionStatus.READY_PARTIAL if partial else DecisionStatus.READY
        )

    if decision.status in READY:
        assert all(status is RuleStatus.PASS for status in every)
        assert all(result.evidence for result in trace.results)
        assert decision.passing == tuple(RuleId)

    policy = make_policy(confidence={"min_decision_confidence": floor})
    held = hold_for_confidence(decision, confidence, policy)
    if held.status in READY:
        assert decision.status in READY
        assert confidence >= floor
    else:
        assert held.hold is not None or held == decision


CONTEXT = make_context()


@settings(max_examples=EXAMPLES, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(behaviours)
@example(dict.fromkeys(RuleId, Behaviour.PASS))
def test_a_missing_broken_or_unpassed_rule_is_never_ready(
    chosen: dict[RuleId, Behaviour],
) -> None:
    registry = RuleRegistry(
        Scripted(rule, behaviour)
        for rule, behaviour in chosen.items()
        if behaviour is not Behaviour.MISSING
    )
    decision = decide(registry.evaluate(CONTEXT))
    every_rule_passes = all(behaviour is Behaviour.PASS for behaviour in chosen.values())
    assert (decision.status is DecisionStatus.READY) == every_rule_passes
    if not every_rule_passes:
        assert decision.status not in READY
        not_passed = {rule for rule, b in chosen.items() if b is not Behaviour.PASS}
        assert not_passed <= {*decision.failing, *decision.unresolved}
