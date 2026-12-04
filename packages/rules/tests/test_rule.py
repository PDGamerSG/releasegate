# pyright: reportUnnecessaryTypeIgnoreComment=true
"""The rule interface and the context it reads."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import BaseModel, ValidationError

from releasegate_core.enums import RuleId, RuleStatus, ToolName
from releasegate_rules.context import RuleContext
from releasegate_rules.result import RuleResult, collect_evidence
from releasegate_rules.rule import RULE_TITLES, Rule

from .conftest import cite, make_context, make_policy, make_records


class ControllingRecords(BaseModel):
    """Stand-in for the output model that RG-045 defines."""

    po_revision: str


class OtherOutput(BaseModel):
    value: int


class ExecutedPo(Rule):
    id = RuleId.R1

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        evidence = collect_evidence(
            revision.executed.evidence
            for revision in ctx.records.po_revisions
            if revision.executed is not None and revision.executed.value
        )
        if evidence is None:
            return [self.unresolved(code="R1.execution_unknown", detail="No executed PO.")]
        return [self.passed(code="R1.po_executed", detail="PO is executed.", evidence=evidence)]


def test_every_rule_has_a_spec_title() -> None:
    assert list(RULE_TITLES) == list(RuleId)
    assert ExecutedPo().title == "Controlling PO revision identified and executed"


def test_rule_helpers_bind_the_rule_id() -> None:
    rule = ExecutedPo()
    passed = rule.passed(code="R1.po_executed", detail="ok", evidence=(cite("Executed"),))
    failed = rule.failed(code="R1.po_on_hold", detail="on hold", evidence=(cite("On hold"),))
    unresolved = rule.unresolved(code="R1.execution_unknown", detail="unclear")
    assert {passed.rule, failed.rule, unresolved.rule} == {RuleId.R1}
    assert [passed.status, failed.status, unresolved.status] == [
        RuleStatus.PASS,
        RuleStatus.FAIL,
        RuleStatus.UNRESOLVED,
    ]


def test_rule_helpers_reject_empty_evidence_by_type_and_at_runtime() -> None:
    rule = ExecutedPo()
    with pytest.raises(ValidationError, match="needs evidence"):
        rule.passed(code="R1.po_executed", detail="ok", evidence=())  # pyright: ignore[reportArgumentType]
    with pytest.raises(ValidationError, match="needs evidence"):
        rule.failed(code="R1.po_on_hold", detail="x", evidence=())  # pyright: ignore[reportArgumentType]


def test_a_rule_without_evidence_reports_unresolved() -> None:
    [result] = ExecutedPo().evaluate(make_context())
    assert result.status is RuleStatus.UNRESOLVED
    assert result.code == "R1.execution_unknown"


def test_context_exposes_as_of_in_the_project_time_zone() -> None:
    ctx = make_context(as_of=datetime(2026, 12, 4, 20, 0, tzinfo=UTC))
    assert ctx.as_of == datetime(2026, 12, 4, 20, 0, tzinfo=UTC)
    assert ctx.as_of_date == date(2026, 12, 5)  # 01:30 the next day in Asia/Kolkata


def test_context_refuses_a_policy_from_another_project() -> None:
    with pytest.raises(ValidationError, match="policy of project BETA"):
        RuleContext(records=make_records(), policy=make_policy(project_id="BETA"))


def test_context_accepts_only_the_outputs_of_tools_2_to_5() -> None:
    with pytest.raises(ValidationError, match="tools 2 to 5"):
        RuleContext(
            records=make_records(),
            policy=make_policy(),
            outputs={ToolName.COMPUTE_RELEASE_WINDOW: OtherOutput(value=1)},
        )


def test_context_output_is_typed() -> None:
    controlling = ControllingRecords(po_revision="3")
    ctx = RuleContext(
        records=make_records(),
        policy=make_policy(),
        outputs={ToolName.RESOLVE_CONTROLLING_RECORDS: controlling},
    )
    assert ctx.output(ToolName.RESOLVE_CONTROLLING_RECORDS, ControllingRecords) is controlling
    assert ctx.output(ToolName.MATCH_CONFIGURATION, OtherOutput) is None
    with pytest.raises(TypeError, match="expected OtherOutput"):
        ctx.output(ToolName.RESOLVE_CONTROLLING_RECORDS, OtherOutput)


def test_context_keeps_the_injected_policy_and_records() -> None:
    policy = make_policy()
    records = make_records()
    ctx = RuleContext(records=records, policy=policy)
    assert ctx.policy is policy
    assert ctx.records is records
