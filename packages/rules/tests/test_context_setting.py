import pytest

from releasegate_core.enums import EvidenceKind, Role
from releasegate_rules.context import RuleContext

from .conftest import make_context, make_policy, make_records


def test_setting_reads_a_dotted_policy_value_with_its_citation() -> None:
    ctx = make_context(make_policy(commercial={"require_deposit": True}))
    value, evidence = ctx.setting("commercial.require_deposit")
    assert value is True
    assert evidence.kind is EvidenceKind.POLICY
    assert evidence.quote == "commercial.require_deposit: true"
    assert evidence.source is not None
    assert "commercial.require_deposit" in evidence.source


def test_setting_renders_role_lists_in_a_stable_order() -> None:
    ctx = make_context()
    value, evidence = ctx.setting("approvals.required_roles")
    assert value == [Role.ENGINEER_OF_RECORD]
    assert evidence.quote == "approvals.required_roles: [engineer_of_record]"


def test_unknown_setting_raises() -> None:
    ctx = RuleContext(records=make_records(), policy=make_policy())
    with pytest.raises(AttributeError):
        ctx.setting("commercial.no_such_setting")
