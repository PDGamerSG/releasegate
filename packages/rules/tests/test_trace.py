"""Proof-trace invariants: all ten rules, in order, each holding its own results."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from releasegate_core.enums import RuleId, RuleStatus
from releasegate_rules.result import RuleResult
from releasegate_rules.rule import RULE_TITLES
from releasegate_rules.trace import ProofTrace, TraceEntry

from .conftest import cite

EVIDENCE = (cite("Executed"),)


def unresolved(rule: RuleId) -> RuleResult:
    return RuleResult.unresolved(rule, code=f"{rule.value}.unclear", detail="unclear")


def entry(rule: RuleId, *results: RuleResult) -> TraceEntry:
    return TraceEntry(rule=rule, title=RULE_TITLES[rule], results=results or (unresolved(rule),))


def test_entry_status_is_the_worst_result() -> None:
    passed = RuleResult.passed(RuleId.R5, code="R5.match", detail="ok", evidence=EVIDENCE)
    failed = RuleResult.failed(RuleId.R5, code="R5.mismatch", detail="no", evidence=EVIDENCE)
    open_ = unresolved(RuleId.R5)
    assert entry(RuleId.R5, passed, passed).status is RuleStatus.PASS
    assert entry(RuleId.R5, passed, open_).status is RuleStatus.UNRESOLVED
    assert entry(RuleId.R5, open_, failed, passed).status is RuleStatus.FAIL


def test_entry_needs_at_least_one_result() -> None:
    with pytest.raises(ValidationError):
        TraceEntry(rule=RuleId.R1, title=RULE_TITLES[RuleId.R1], results=())


def test_entry_holds_only_its_own_rule() -> None:
    with pytest.raises(ValidationError, match="R1 entry holds results of"):
        TraceEntry(rule=RuleId.R1, title="x", results=(unresolved(RuleId.R2),))


@pytest.mark.parametrize(
    "rules",
    [
        list(RuleId)[:-1],
        [RuleId.R2, RuleId.R1, *list(RuleId)[2:]],
        [*list(RuleId), RuleId.R10],
    ],
    ids=["missing", "out-of-order", "repeated"],
)
def test_trace_covers_every_rule_once_in_order(rules: list[RuleId]) -> None:
    with pytest.raises(ValidationError, match="R1 to R10 once each"):
        ProofTrace(entries=tuple(entry(rule) for rule in rules))


def test_trace_serializes_rule_status_for_readers() -> None:
    trace = ProofTrace(entries=tuple(entry(rule) for rule in RuleId))
    data = trace.model_dump(mode="json")
    assert data["entries"][0]["status"] == "unresolved"
    assert data["entries"][0]["title"] == RULE_TITLES[RuleId.R1]
