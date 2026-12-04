"""Registry order, failure handling and the proof trace it builds."""

from __future__ import annotations

from enum import StrEnum

import pytest
from hypothesis import given
from hypothesis import strategies as st

from releasegate_core.enums import RuleId, RuleStatus
from releasegate_rules.context import RuleContext
from releasegate_rules.registry import RuleRegistry
from releasegate_rules.result import RuleResult
from releasegate_rules.rule import RULE_TITLES, Rule

from .conftest import cite, make_context


class Behaviour(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNRESOLVED = "unresolved"
    RAISE = "raise"
    EMPTY = "empty"
    FOREIGN = "foreign"
    MISSING = "missing"


class Scripted(Rule):
    """A rule whose outcome a test chooses."""

    def __init__(self, rule_id: RuleId, behaviour: Behaviour, calls: list[RuleId] | None = None):
        self.id = rule_id
        self.behaviour = behaviour
        self.calls = calls if calls is not None else []

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        self.calls.append(self.id)
        code = f"{self.id.value}.scripted"
        evidence = (cite(f"{self.id.value} evidence"),)
        inputs = {"package": ctx.records.package_id}
        match self.behaviour:
            case Behaviour.PASS:
                return [self.passed(code=code, detail="ok", evidence=evidence, inputs=inputs)]
            case Behaviour.FAIL:
                return [self.failed(code=code, detail="no", evidence=evidence, inputs=inputs)]
            case Behaviour.UNRESOLVED:
                return [self.unresolved(code=code, detail="unclear", inputs=inputs)]
            case Behaviour.RAISE:
                raise ValueError("Main breaker 4000AF could not be parsed")
            case Behaviour.EMPTY:
                return []
            case Behaviour.FOREIGN:
                other = RuleId.R2 if self.id is RuleId.R1 else RuleId.R1
                return [
                    RuleResult.passed(
                        other, code=f"{other.value}.scripted", detail="ok", evidence=evidence
                    )
                ]
            case Behaviour.MISSING:
                raise AssertionError("a missing rule is never registered")


def registry_for(behaviours: dict[RuleId, Behaviour]) -> RuleRegistry:
    return RuleRegistry(
        Scripted(rule_id, behaviour)
        for rule_id, behaviour in behaviours.items()
        if behaviour is not Behaviour.MISSING
    )


def all_pass() -> dict[RuleId, Behaviour]:
    return dict.fromkeys(RuleId, Behaviour.PASS)


def test_rules_run_in_r1_to_r10_order_whatever_the_registration_order() -> None:
    calls: list[RuleId] = []
    registry = RuleRegistry()
    for rule_id in reversed(RuleId):
        registry.register(Scripted(rule_id, Behaviour.PASS, calls))
    trace = registry.evaluate(make_context())
    assert calls == list(RuleId)
    assert registry.ids == list(RuleId)
    assert [entry.rule for entry in trace.entries] == list(RuleId)


def test_a_rule_id_registers_once() -> None:
    registry = RuleRegistry([Scripted(RuleId.R5, Behaviour.PASS)])
    with pytest.raises(ValueError, match="already registered for R5"):
        registry.register(Scripted(RuleId.R5, Behaviour.FAIL))


def test_a_rule_must_name_its_id() -> None:
    class Nameless(Rule):
        def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
            return []

    with pytest.raises(TypeError, match="must set id"):
        RuleRegistry([Nameless()])


def test_registry_lookup() -> None:
    rule = Scripted(RuleId.R3, Behaviour.PASS)
    registry = RuleRegistry([rule])
    assert registry.get(RuleId.R3) is rule
    assert registry.get(RuleId.R4) is None
    assert RuleId.R3 in registry
    assert len(registry) == 1
    assert list(registry) == [rule]


def test_a_rule_that_raises_is_unresolved_and_the_others_still_run() -> None:
    behaviours = all_pass() | {RuleId.R3: Behaviour.RAISE}
    trace = registry_for(behaviours).evaluate(make_context())
    [result] = trace.entry(RuleId.R3).results
    assert result.status is RuleStatus.UNRESOLVED
    assert result.code == "R3.rule_error"
    assert result.inputs == {"error": "ValueError"}
    assert "4000AF" not in result.detail
    assert trace.rules_with(RuleStatus.PASS) == [r for r in RuleId if r is not RuleId.R3]


def test_a_raising_rule_is_logged_without_its_message(caplog: pytest.LogCaptureFixture) -> None:
    registry_for({RuleId.R5: Behaviour.RAISE}).evaluate(make_context())
    [record] = [r for r in caplog.records if r.name == "releasegate_rules.registry"]
    assert record.__dict__["rule"] == "R5"
    assert record.__dict__["error"] == "ValueError"
    assert "4000AF" not in record.getMessage()


def test_a_rule_with_no_result_is_unresolved() -> None:
    trace = registry_for(all_pass() | {RuleId.R7: Behaviour.EMPTY}).evaluate(make_context())
    [result] = trace.entry(RuleId.R7).results
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R7.no_result")


def test_a_rule_returning_another_rules_result_is_unresolved() -> None:
    trace = registry_for(all_pass() | {RuleId.R1: Behaviour.FOREIGN}).evaluate(make_context())
    [result] = trace.entry(RuleId.R1).results
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R1.invalid_result")
    assert trace.status_of(RuleId.R2) is RuleStatus.PASS


def test_a_rule_returning_a_non_result_is_unresolved() -> None:
    class Sloppy(Rule):
        id = RuleId.R9

        def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
            return ["pass"]  # type: ignore[list-item]

    trace = RuleRegistry([Sloppy()]).evaluate(make_context())
    assert trace.entry(RuleId.R9).results[0].code == "R9.invalid_result"


def test_an_unregistered_rule_is_unresolved_never_pass() -> None:
    trace = registry_for({RuleId.R1: Behaviour.PASS}).evaluate(make_context())
    assert trace.rules_with(RuleStatus.PASS) == [RuleId.R1]
    for rule_id in list(RuleId)[1:]:
        [result] = trace.entry(rule_id).results
        assert result.code == f"{rule_id.value}.not_registered"
        assert result.status is RuleStatus.UNRESOLVED


def test_proof_trace_shows_titles_inputs_and_results_in_order() -> None:
    behaviours = all_pass() | {RuleId.R5: Behaviour.FAIL, RuleId.R6: Behaviour.UNRESOLVED}
    trace = registry_for(behaviours).evaluate(make_context())
    assert [entry.title for entry in trace.entries] == [RULE_TITLES[r] for r in RuleId]
    r5 = trace.entry(RuleId.R5)
    assert r5.title == "Configuration match"
    assert r5.status is RuleStatus.FAIL
    assert r5.results[0].inputs == {"package": "SWGR-A"}
    assert r5.results[0].evidence[0].quote == "R5 evidence"
    assert trace.rules_with(RuleStatus.FAIL) == [RuleId.R5]
    assert trace.rules_with(RuleStatus.UNRESOLVED) == [RuleId.R6]


def test_proof_trace_becomes_envelope_findings_in_order() -> None:
    trace = registry_for(all_pass() | {RuleId.R5: Behaviour.FAIL}).evaluate(make_context())
    findings = trace.findings()
    assert [f.rule for f in findings] == [r.value for r in RuleId]
    assert findings[4].status is RuleStatus.FAIL
    assert findings[4].code == "R5.scripted"
    assert all(f.evidence for f in findings)


behaviours_strategy = st.fixed_dictionaries(
    {rule_id: st.sampled_from(list(Behaviour)) for rule_id in RuleId}
)


@given(behaviours_strategy)
def test_only_a_rule_that_passed_with_evidence_shows_as_passing(
    behaviours: dict[RuleId, Behaviour],
) -> None:
    trace = registry_for(behaviours).evaluate(make_context())
    assert [entry.rule for entry in trace.entries] == list(RuleId)
    for entry in trace.entries:
        assert (entry.status is RuleStatus.PASS) == (behaviours[entry.rule] is Behaviour.PASS)
        assert (entry.status is RuleStatus.FAIL) == (behaviours[entry.rule] is Behaviour.FAIL)
    for result in trace.results:
        assert result.status is RuleStatus.UNRESOLVED or result.evidence
