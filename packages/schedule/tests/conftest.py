"""Shared builders for schedule tests: synthetic quotes, schedules and readiness verdicts.

Values mirror the synthetic Alpha set (policies/alpha.yaml, the Alpha quotes and the
schedule's ROS dates). Every record is labeled synthetic.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from releasegate_core.enums import (
    ClockBasis,
    Disposition,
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
from releasegate_core.policy import Policy, load_policy
from releasegate_core.records import (
    Grounded,
    PackageRecords,
    PoRevision,
    Quote,
    ScheduleActivity,
    Stamp,
)

ROOT = Path(__file__).resolve().parents[3]
ALPHA_POLICY: Policy = load_policy(ROOT / "policies" / "alpha.yaml", relative_to=ROOT)
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
"""9:00 on 7 December 2026 in Asia/Kolkata, the Alpha time zone."""


def cite(doc_id: str, quote: str, page: int = 1) -> Evidence:
    return Evidence(
        doc_id=doc_id,
        sha256=hashlib.sha256(doc_id.encode()).hexdigest(),
        page=page,
        quote=quote,
    )


def g[T](value: T, doc_id: str, quote: str) -> Grounded[T]:
    return Grounded[T](value=value, evidence=cite(doc_id, quote))


def quote(
    *,
    doc_id: str = "quote-q-sg-2231",
    lead: tuple[str | None, str | None] = ("38", "44"),
    basis: ClockBasis | None = ClockBasis.FROM_RELEASE,
    week_type: WeekType | None = WeekType.CALENDAR,
    transit: int | None = 12,
    package: str | None = "SWGR-A",
    quote_date: date | None = date(2026, 4, 10),
    validity: date | None = date(2027, 1, 31),
    ambiguities: tuple[str, ...] = (),
    number: str | None = "Q-SG-2231",
) -> Quote:
    low, high = lead
    return Quote(
        doc_id=doc_id,
        quote_number=g(number, doc_id, f"Quote {number}") if number else None,
        quote_date=g(quote_date, doc_id, f"Date {quote_date}") if quote_date else None,
        package_tag=g(package, doc_id, f"Package {package}") if package else None,
        lead_time_min_weeks=g(Decimal(low), doc_id, f"{low}-{high} weeks") if low else None,
        lead_time_max_weeks=g(Decimal(high), doc_id, f"{low}-{high} weeks") if high else None,
        clock_basis=g(basis, doc_id, f"basis {basis.value}") if basis else None,
        week_type=g(week_type, doc_id, f"{week_type.value} weeks") if week_type else None,
        transit_days=g(transit, doc_id, f"{transit} calendar days") if transit else None,
        validity_date=g(validity, doc_id, f"Valid until {validity}") if validity else None,
        ambiguities=list(ambiguities),
    )


def ros_activity(
    ros: date, *, package: str = "SWGR-A", code: str | None = None, float_days: int | None = None
) -> ScheduleActivity:
    code = code or f"{package}-ROS"
    return ScheduleActivity(
        doc_id="schedule-xer",
        activity_code=code,
        name=g(f"{package}: Delivered to site", "schedule-xer", code),
        package_tag=g(package, "schedule-xer", package),
        duration_days=0,
        ros_date=g(ros, "schedule-xer", f"{code} {ros.isoformat()}"),
        total_float_days=g(float_days, "schedule-xer", f"TF {float_days}")
        if float_days is not None
        else None,
    )


def records(
    *quotes: Quote,
    ros: date | None = date(2027, 11, 15),
    package: str = "SWGR-A",
    as_of: datetime = AS_OF,
    stamps: tuple[Stamp, ...] = (),
    pos: tuple[PoRevision, ...] = (),
    activities: tuple[ScheduleActivity, ...] = (),
) -> PackageRecords:
    schedule = list(activities)
    if ros is not None:
        schedule.append(ros_activity(ros, package=package))
    return PackageRecords(
        project_id="ALPHA",
        package_id=package,
        package_type=PackageType.SWITCHGEAR,
        as_of=as_of,
        synthetic_data=True,
        quotes=list(quotes),
        schedule_activities=schedule,
        stamps=list(stamps),
        po_revisions=list(pos),
    )


def stamp(day: date, disposition: Disposition = Disposition.APPROVED) -> Stamp:
    doc = f"stamp-{day.isoformat()}"
    return Stamp(
        doc_id=doc,
        disposition=g(disposition, doc, disposition.value.upper()),
        stamp_date=g(day, doc, f"Date: {day.isoformat()}"),
    )


def po(day: date, revision: str = "0", *, executed: bool = True) -> PoRevision:
    doc = f"po-alpha-1001-r{revision}"
    return PoRevision(
        doc_id=doc,
        po_number=g("PO-ALPHA-1001", doc, "PO-ALPHA-1001"),
        revision=g(revision, doc, f"Revision {revision}"),
        revision_date=g(day, doc, f"Dated {day.isoformat()}"),
        executed=g(executed, doc, "Executed" if executed else "Not executed"),
    )


def readiness(
    status: EnvelopeStatus,
    failing: tuple[str, ...] = (),
    *,
    package: str = "SWGR-A",
    project: str = "ALPHA",
    unresolved: tuple[str, ...] = (),
    role: Role = Role.ENGINEER_OF_RECORD,
    due: date | None = None,
) -> Envelope:
    """A readiness verdict: every rule passes except ``failing`` and ``unresolved``."""

    def outcome(rule: str) -> RuleStatus:
        if rule in failing:
            return RuleStatus.FAIL
        return RuleStatus.UNRESOLVED if rule in unresolved else RuleStatus.PASS

    findings = [
        Finding(
            rule=rule.value,
            status=outcome(rule.value),
            detail=f"{rule.value} is {outcome(rule.value).value}.",
            evidence=[cite(f"doc-{package.lower()}", f"{rule.value} evidence")],
        )
        for rule in RuleId
    ]
    open_rules = (*failing, *unresolved)
    handoff = (
        Handoff(
            role=role,
            reason=f"{open_rules[0]} is open",
            evidence_needed="An approved resubmittal",
            rule=open_rules[0],
            due_date=due,
        )
        if open_rules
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
        summary="Synthetic readiness verdict.",
        findings=findings,
        handoff=handoff,
        handoffs=[handoff] if handoff else [],
    )
