"""compute_release_window and rank_release_priority over MCP: the library envelopes,
served unchanged apart from the run id and timing, and refused input as tool errors."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.enums import (
    ClockBasis,
    EnvelopeStatus,
    PackageType,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
    WeekType,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import load_policy
from releasegate_core.records import Grounded, PackageRecords, Quote, ScheduleActivity
from releasegate_mcp.server import build_server
from releasegate_schedule.window import compute_release_window

from .conftest import POLICIES, call, error_text, make_settings

AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
RUN_FIELDS = {"run_id", "timing_ms"}


def cite(doc_id: str, quote: str) -> Evidence:
    return Evidence(
        doc_id=doc_id, sha256=hashlib.sha256(doc_id.encode()).hexdigest(), page=1, quote=quote
    )


def g[T](value: T, doc_id: str, quote: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(doc_id, quote))


def swgr_a(
    *, basis: ClockBasis | None = ClockBasis.FROM_RELEASE, project: str = "ALPHA"
) -> PackageRecords:
    """Synthetic SWGR-A: 38-44 calendar weeks from release, 12 days transit, ROS 15 Nov 2027."""
    doc = "quote-q-sg-2231"
    quote = Quote(
        doc_id=doc,
        quote_number=g("Q-SG-2231", doc, "Quote Q-SG-2231"),
        package_tag=g("SWGR-A", doc, "SWGR-A"),
        lead_time_min_weeks=g(Decimal(38), doc, "38-44 calendar weeks"),
        lead_time_max_weeks=g(Decimal(44), doc, "38-44 calendar weeks"),
        clock_basis=g(basis, doc, "after release to manufacture") if basis else None,
        week_type=g(WeekType.CALENDAR, doc, "calendar weeks"),
        transit_days=g(12, doc, "12 calendar days"),
        validity_date=g(date(2027, 1, 31), doc, "Valid until 2027-01-31"),
    )
    ros = ScheduleActivity(
        doc_id="schedule-xer",
        activity_code="SWGR-A-ROS",
        name=g("SWGR-A: Delivered to site", "schedule-xer", "SWGR-A-ROS"),
        package_tag=g("SWGR-A", "schedule-xer", "SWGR-A"),
        duration_days=0,
        ros_date=g(date(2027, 11, 15), "schedule-xer", "SWGR-A-ROS 2027-11-15"),
        total_float_days=g(42, "schedule-xer", "TF 336 h"),
    )
    return PackageRecords(
        project_id=project,
        package_id="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        as_of=AS_OF,
        synthetic_data=True,
        quotes=[quote],
        schedule_activities=[ros],
    )


def verdict(
    status: EnvelopeStatus, failing: str | None = None, package: str = "SWGR-A"
) -> Envelope:
    handoff = (
        Handoff(
            role=Role.ENGINEER_OF_RECORD,
            reason="Configuration changed after approval",
            evidence_needed="An approved resubmittal",
            rule=failing,
        )
        if failing
        else None
    )
    return Envelope(
        tool=ToolName.CHECK_RELEASE_READINESS,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id="ALPHA",
        package_id=package,
        synthetic_data=True,
        status=status,
        confidence=0.9,
        summary="Synthetic verdict.",
        findings=[
            Finding(
                rule=r.value,
                status=RuleStatus.FAIL if r.value == failing else RuleStatus.PASS,
                detail=r.value,
                evidence=[cite("sub-262300-003-rb", r.value)],
            )
            for r in RuleId
        ],
        handoff=handoff,
        handoffs=[handoff] if handoff else [],
    )


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _json(model: Any) -> Any:
    return model.model_dump(mode="json", by_alias=True)


def test_the_window_tool_returns_the_library_envelope(server: MCPServer) -> None:
    records = swgr_a()
    result = call(server, "compute_release_window", {"records": _json(records)})
    assert not result.is_error
    served = result.structured_content
    assert served is not None
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    direct = _json(compute_release_window(records, policy))
    assert {k: v for k, v in served.items() if k not in RUN_FIELDS} == {
        k: v for k, v in direct.items() if k not in RUN_FIELDS
    }
    assert served["tool"] == "compute_release_window"
    assert served["result"]["latest_release"] == "2026-12-16"
    assert served["result"]["slack_days"] == 9
    assert served["result"]["schedule_activity"]["total_float_days"] == 42


def test_the_window_tool_reads_a_readiness_verdict(server: MCPServer) -> None:
    records = swgr_a(basis=ClockBasis.FROM_DRAWING_APPROVAL)
    blocked = verdict(EnvelopeStatus.BLOCKED, "R5")
    result = call(
        server, "compute_release_window", {"records": _json(records), "readiness": _json(blocked)}
    )
    served = result.structured_content
    assert served is not None
    assert served["result"]["binding_event"] == "resubmittal"
    assert served["result"]["latest_release"] == "2026-12-02"


def test_an_unstated_clock_basis_asks_the_supplier(server: MCPServer) -> None:
    result = call(server, "compute_release_window", {"records": _json(swgr_a(basis=None))})
    served = result.structured_content
    assert served is not None
    assert served["status"] == "needs_human"
    assert served["handoff"]["role"] == "supplier"
    assert "receipt of order" in served["handoff"]["question"]


def test_a_verdict_for_another_package_is_a_tool_error(server: MCPServer) -> None:
    other = verdict(EnvelopeStatus.READY, package="UPS-1")
    result = call(
        server, "compute_release_window", {"records": _json(swgr_a()), "readiness": _json(other)}
    )
    assert "UPS-1" in error_text(result)


def test_a_project_without_a_policy_is_refused(server: MCPServer) -> None:
    result = call(server, "compute_release_window", {"records": _json(swgr_a(project="NOPE"))})
    assert "No release policy" in error_text(result)


def test_the_priority_tool_ranks_verdicts_and_windows(server: MCPServer) -> None:
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    window = compute_release_window(swgr_a(), policy)
    envelopes = [_json(verdict(EnvelopeStatus.BLOCKED, "R5")), _json(window)]
    result = call(server, "rank_release_priority", {"envelopes": envelopes})
    assert not result.is_error
    served = result.structured_content
    assert served is not None
    assert served["tool"] == "rank_release_priority"
    [row] = served["result"]["rows"]
    assert row["package_id"] == "SWGR-A"
    assert row["owner_role"] == "engineer_of_record"
    assert row["due_date"] == "2026-12-14"
    assert row["total_float_days"] == 42


def test_the_priority_tool_refuses_other_tools(server: MCPServer) -> None:
    wrong = verdict(EnvelopeStatus.READY).model_copy(
        update={"tool": ToolName.CHECK_AUTHORITY, "status": EnvelopeStatus.OK}
    )
    result = call(server, "rank_release_priority", {"envelopes": [_json(wrong)]})
    assert "check_authority" in error_text(result)
