"""check_release_readiness over MCP: the library's verdict, chained into the view tools."""

from __future__ import annotations

from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.enums import RuleId
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import load_policy
from releasegate_core.records import PackageRecords
from releasegate_mcp.server import build_server
from releasegate_rules.readiness import check_release_readiness

from .conftest import POLICIES, call, error_text, make_settings, swgr_a_records

VOLATILE = {"run_id", "timing_ms"}


@pytest.fixture(scope="module")
def records() -> PackageRecords:
    return swgr_a_records()


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _args(records: PackageRecords) -> dict[str, Any]:
    return {"records": records.model_dump(mode="json", by_alias=True)}


def _verdict(server: MCPServer, records: PackageRecords) -> dict[str, Any]:
    result = call(server, "check_release_readiness", _args(records))
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def test_the_served_verdict_is_the_library_verdict(
    server: MCPServer, records: PackageRecords
) -> None:
    served = _verdict(server, records)
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    direct = check_release_readiness(records, policy, run_id=new_id(IdPrefix.RUN)).model_dump(
        mode="json", by_alias=True
    )
    assert {k: v for k, v in served.items() if k not in VOLATILE} == {
        k: v for k, v in direct.items() if k not in VOLATILE
    }
    assert served["schema"] == "releasegate/1.0"
    assert served["tool"] == "check_release_readiness"


def test_a_package_without_a_submittal_is_not_ready_and_hands_off(
    server: MCPServer, records: PackageRecords
) -> None:
    out = _verdict(server, records)
    assert out["status"] in {"blocked", "needs_human"}
    assert out["handoff"]["role"]
    assert out["handoff"]["evidence_needed"]
    assert out["synthetic_data"] is True
    assert {f["rule"] for f in out["findings"]} >= {rule.value for rule in RuleId}
    assert [entry["rule"] for entry in out["result"]["proof_trace"]] == [r.value for r in RuleId]


def test_the_verdict_chains_into_drafts_and_the_calendar(
    server: MCPServer, records: PackageRecords
) -> None:
    verdict = _verdict(server, records)
    drafts = call(server, "draft_actions", {"envelopes": [verdict]})
    assert not drafts.is_error, drafts.content
    assert drafts.structured_content is not None
    assert drafts.structured_content["result"]["drafts"]
    calendar = call(server, "calendar_events", {"envelopes": [verdict]})
    assert not calendar.is_error, calendar.content


def test_a_project_without_a_policy_is_refused(server: MCPServer, records: PackageRecords) -> None:
    other = records.model_copy(update={"project_id": "OMEGA"})
    text = error_text(call(server, "check_release_readiness", _args(other)))
    assert "No release policy for project 'OMEGA'" in text


def test_records_under_a_differently_cased_project_id_are_refused(
    server: MCPServer, records: PackageRecords
) -> None:
    other = records.model_copy(update={"project_id": "alpha"})
    text = error_text(call(server, "check_release_readiness", _args(other)))
    assert "cannot be decided" in text
