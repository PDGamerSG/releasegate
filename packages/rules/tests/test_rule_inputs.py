"""Rules read a specialist output only when it describes their package and moment."""

from datetime import timedelta

import pytest

from releasegate_core.enums import RuleStatus, ToolName
from releasegate_rules.checks import ControllingPoExecuted
from releasegate_rules.checks.inputs import StaleOutputError, controlling_records
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.registry import run_rule

from .conftest import make_policy, make_records
from .test_controlling import D1, D2, po


def test_output_for_the_same_package_and_moment_is_used() -> None:
    policy = make_policy()
    unsigned = make_records(po_revisions=[po("1", D1), po("2", D2, executed=False)])
    signed = make_records(po_revisions=[po("1", D1), po("2", D2)])
    ctx = RuleContext(
        records=signed,
        policy=policy,
        outputs={
            ToolName.RESOLVE_CONTROLLING_RECORDS: resolve_controlling_records(unsigned, policy)
        },
    )
    (result,) = run_rule(ControllingPoExecuted(), ctx)
    assert (result.status, result.code) == (RuleStatus.FAIL, "R1.latest_unsigned")


@pytest.mark.parametrize(
    "change",
    [
        {"package_id": "SWGR-B"},
        {"as_of": make_records().as_of - timedelta(days=1)},
    ],
)
def test_output_for_another_package_or_moment_is_unresolved(change: dict[str, object]) -> None:
    policy = make_policy()
    other = make_records(po_revisions=[po("1", D1)], **change)
    ctx = RuleContext(
        records=make_records(po_revisions=[po("1", D1)]),
        policy=policy,
        outputs={ToolName.RESOLVE_CONTROLLING_RECORDS: resolve_controlling_records(other, policy)},
    )
    with pytest.raises(StaleOutputError):
        controlling_records(ctx)
    (result,) = run_rule(ControllingPoExecuted(), ctx)
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R1.rule_error")
    assert result.inputs == {"error": "StaleOutputError"}
