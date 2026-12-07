"""Synthetic inputs for the release window and priority routes: the Alpha SWGR-A quote
and ROS activity, and readiness verdicts built field by field. Nothing here is read from
data/answer_keys or eval."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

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
from releasegate_core.records import Grounded, PackageRecords, Quote, ScheduleActivity

POLICIES = Path(__file__).resolve().parents[3] / "policies"
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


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
    status: EnvelopeStatus,
    failing: str | None = None,
    *,
    package: str = "SWGR-A",
    project: str = "ALPHA",
) -> Envelope:
    """A synthetic readiness verdict; ``failing`` names the one rule that fails, or that
    is unresolved when the verdict is needs_human."""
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
        project_id=project,
        package_id=package,
        synthetic_data=True,
        status=status,
        confidence=0.9,
        summary="Synthetic verdict.",
        findings=[
            Finding(
                rule=r.value,
                status=(
                    RuleStatus.PASS
                    if r.value != failing
                    else RuleStatus.UNRESOLVED
                    if status is EnvelopeStatus.NEEDS_HUMAN
                    else RuleStatus.FAIL
                ),
                detail=r.value,
                evidence=[cite("sub-262300-003-rb", r.value)],
            )
            for r in RuleId
        ],
        handoff=handoff,
        handoffs=[handoff] if handoff else [],
    )


def as_json(model: Any) -> Any:
    return model.model_dump(mode="json", by_alias=True)
