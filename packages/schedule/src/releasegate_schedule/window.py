"""``compute_release_window`` (SPEC §5 tool 7, §7.1): the latest safe release date.

The calculation walks back from the required-on-site (ROS) date, one step at a time,
each on the calendar it belongs to:

1. **Latest arrival.** ROS less the site receiving and inspection buffer
   (``window.site_buffer_days``, calendar days), rolled back to a site workday.
2. **Latest ship.** The latest arrival less transit (calendar days, from the quote, or the
   policy default labeled as an assumption), rolled back to a factory workday.
3. **Lead time.** The quoted range ``[LT_min, LT_max]`` subtracted from the latest ship
   date in the quote's week type: calendar weeks are seven days, working weeks are counted
   on the factory calendar. The result is rolled back to a factory workday.

What that date means depends on the quote's clock basis:

* ``from_release``: it is the latest release to manufacture (conservative with
  ``LT_max``, optimistic with ``LT_min``).
* ``from_drawing_approval``: it is the latest drawing approval. With approval pending it
  is the binding date. When a resubmittal is still needed, one review cycle
  (``window.review_cycle_days``) comes off first and the binding date is the latest
  resubmittal. A supplied readiness verdict decides which: a failing R2, R3, R5 or R7
  finding means another review cycle; no open R2, R3, R5, R6 or R7 finding and a passing
  R3 means the drawings are approved, so the clock started on the approval stamp's date.
* ``aro``: the clock started when the order was received, taken as the date of the latest
  executed PO revision on file (the latest is the conservative choice). The expected ship
  date is compared with the latest ship date. With no executed order on file the date
  above is the latest order date.

``slack_days = latest_release - as_of`` in calendar days; when the clock is already
running it is ``latest_ship - expected_ship``. Negative slack means the window has closed,
and the output says by how many days.

Nothing is defaulted silently. A quote that does not state its clock basis, states it
ambiguously, or does not state its week type (unless the policy names one, which is then
cited as an assumption) gives ``needs_human`` with the exact question for the supplier.
A missing ROS date asks the scheduler. Every input is listed with its source, and every
finding cites its evidence. No model is called.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Final

from releasegate_core.enums import (
    ClockBasis,
    Disposition,
    EnvelopeStatus,
    EvidenceKind,
    Role,
    RuleStatus,
    ToolName,
    WeekType,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords, Quote, Readability
from releasegate_core.release_window import (
    ApprovalStatus,
    BindingEvent,
    InputSource,
    ReleaseWindowResult,
    ScheduleLink,
    TransitSource,
    WindowInput,
)
from releasegate_core.snapshot import snapshot_hash
from releasegate_schedule.calendars import BasisNeeded, CalendarError, WorkCalendar
from releasegate_schedule.critical_path import critical_path

RESUBMITTAL_RULES: Final = frozenset({"R2", "R3", "R5", "R7"})
"""Readiness rules whose failure means the drawings need another review cycle."""
APPROVAL_RULES: Final = frozenset({"R2", "R3", "R5", "R6", "R7"})
"""Readiness rules that must all be settled for the drawings to count as approved."""
DOCUMENT_INPUTS: Final = ("ros_date", "lead_time", "clock_basis", "week_type", "transit")
"""Inputs that should come from documents. Each one that does not lowers confidence."""
QUOTE_VALIDITY_RULE: Final = "quote_validity"

BINDING_LABELS: Final[dict[BindingEvent, str]] = {
    BindingEvent.RELEASE_TO_MANUFACTURE: "latest safe release",
    BindingEvent.DRAWING_APPROVAL: "latest drawing approval",
    BindingEvent.RESUBMITTAL: "latest resubmittal",
    BindingEvent.PURCHASE_ORDER: "latest order date",
}


class WindowInputError(ValueError):
    """The request cannot be used, for example a readiness verdict of another package."""


@dataclass
class _Missing:
    name: str
    role: Role
    reason: str
    evidence_needed: str
    question: str | None = None


@dataclass
class _Plan:
    """What the calculation has learned so far: inputs, findings and gaps."""

    inputs: list[WindowInput] = field(default_factory=list[WindowInput])
    findings: list[Finding] = field(default_factory=list[Finding])
    missing: list[_Missing] = field(default_factory=list[_Missing])
    warnings: list[str] = field(default_factory=list[str])
    handoffs: list[Handoff] = field(default_factory=list[Handoff])
    grounding: list[float] = field(default_factory=list[float])
    documented: set[str] = field(default_factory=set[str])

    def given(
        self,
        name: str,
        value: str,
        source: InputSource,
        evidence: list[Evidence],
        *,
        rule: str,
        detail: str,
        confidence: float | None = None,
    ) -> None:
        self.inputs.append(WindowInput(name=name, value=value, source=source, evidence=evidence))
        self.findings.append(
            Finding(rule=rule, status=RuleStatus.PASS, detail=detail, evidence=evidence)
        )
        if confidence is not None:
            self.grounding.append(confidence)
        if source not in (InputSource.ASSUMPTION, InputSource.MISSING):
            self.documented.add(name)

    def lacking(
        self, name: str, missing: _Missing, *, rule: str, evidence: list[Evidence] | None = None
    ) -> None:
        cited = list(evidence or [])
        self.inputs.append(
            WindowInput(name=name, value=None, source=InputSource.MISSING, evidence=cited)
        )
        self.findings.append(
            Finding(
                rule=rule,
                status=RuleStatus.UNRESOLVED,
                detail=missing.reason,
                code=f"{name}_missing",
                evidence=cited,
            )
        )
        self.missing.append(missing)


@dataclass(frozen=True)
class _Dates:
    binding: BindingEvent | None = None
    latest_release: date | None = None
    optimistic_release: date | None = None
    latest_approval: date | None = None
    latest_resubmittal: date | None = None
    clock_start: date | None = None
    expected_ship: date | None = None
    optimistic_ship: date | None = None
    slack: int | None = None
    optimistic_slack: int | None = None


def compute_release_window(
    records: PackageRecords,
    policy: Policy,
    *,
    readiness: Envelope | None = None,
    run_id: str | None = None,
) -> Envelope:
    """Tool 7's ``releasegate/1.0`` envelope for one package as of ``records.as_of``.

    ``readiness`` is the package's ``check_release_readiness`` envelope, when there is
    one. It only matters for approval-based and ARO quotes: it says whether a resubmittal
    is still needed and whether release is still gated by drawings.
    """
    started = time.perf_counter()
    # Same canonical records-and-policy input used by check_release_readiness.
    input_hash = snapshot_hash({"records": records, "policy": policy})
    _check_readiness(records, readiness, input_hash)
    today = records.as_of.astimezone(policy.zone).date()
    factory = WorkCalendar.from_policy(policy.window.factory_calendar)
    site = WorkCalendar.from_policy(policy.window.site_calendar)
    plan = _Plan()
    plan.inputs.append(
        WindowInput(
            name="assessment_input_hash",
            value=input_hash,
            source=InputSource.READINESS,
            evidence=[
                Evidence(kind=EvidenceKind.INPUT, source="records and policy", quote=input_hash)
            ],
        )
    )

    quote = _select_quote(records, today, plan)
    ros = _ros_date(records, plan)
    buffer = policy.window.site_buffer_days
    plan.given(
        "site_buffer_days",
        f"{buffer} days",
        InputSource.POLICY,
        [policy.cite("window.site_buffer_days", f"site_buffer_days: {buffer}")],
        rule="site_buffer",
        detail=f"{buffer} days for receiving and inspection before ROS, from policy.",
    )
    lead = _lead_time(quote, plan)
    basis = _clock_basis(quote, plan)
    week_type = _week_type(quote, policy, plan)
    transit, transit_source = _transit(quote, policy, plan)
    _calendars(policy, plan)
    _supplier_handoff(quote, plan)
    link = _schedule_link(records, site, today, plan)
    cost = _cost_of_delay(records.package_id, policy, plan)

    approval = ApprovalStatus.UNKNOWN if readiness is None else _approval_status(readiness)[0]

    status = EnvelopeStatus.OK
    dates = _Dates()
    latest_arrival: date | None = None
    latest_ship: date | None = None
    gated: bool | None = None
    review_cycle: int | None = None
    error: str | None = None
    complete = (
        not plan.missing
        and ros is not None
        and lead is not None
        and basis is not None
        and week_type is not None
        and transit is not None
    )
    if complete:
        assert ros is not None
        assert lead is not None
        assert basis is not None
        assert week_type is not None
        assert transit is not None
        try:
            latest_arrival = site.roll_back(_shift(ros, -buffer))
            latest_ship = factory.roll_back(_shift(latest_arrival, -transit))
            steps = _Steps(factory, site, week_type, lead, latest_ship, today)
            match basis:
                case ClockBasis.FROM_RELEASE:
                    dates = steps.deadline(BindingEvent.RELEASE_TO_MANUFACTURE)
                case ClockBasis.FROM_DRAWING_APPROVAL:
                    dates, review_cycle = _from_approval(
                        records, policy, readiness, steps, plan, today
                    )
                case ClockBasis.ARO:
                    dates, gated = _from_order(records, readiness, steps, plan, today)
                case ClockBasis.UNSTATED:  # pragma: no cover - rejected by _clock_basis
                    raise AssertionError("an unstated clock basis never reaches the dates")
        except CalendarError as exc:
            error = str(exc)
    if plan.missing:
        status = EnvelopeStatus.NEEDS_HUMAN
    elif error is not None:
        status = EnvelopeStatus.ERROR

    closed = dates.slack is not None and dates.slack < 0
    action_due = _action_due(dates, site, policy.window.action_lead_days, today)
    result = ReleaseWindowResult(
        clock_basis=basis or ClockBasis.UNSTATED,
        week_type=week_type or WeekType.UNSTATED,
        lead_time_weeks=_weeks_pair(lead),
        ros_date=ros,
        transit_days=transit,
        transit_source=transit_source,
        site_buffer_days=buffer,
        approval_status=approval if basis is ClockBasis.FROM_DRAWING_APPROVAL else None,
        as_of_date=today,
        factory_calendar=factory.name,
        site_calendar=site.name,
        review_cycle_days=review_cycle,
        binding_event=dates.binding,
        clock_start=dates.clock_start,
        latest_arrival=latest_arrival,
        latest_ship=latest_ship,
        latest_approval=dates.latest_approval,
        latest_resubmittal=dates.latest_resubmittal,
        latest_release=dates.latest_release,
        optimistic_release=dates.optimistic_release,
        expected_ship=dates.expected_ship,
        optimistic_ship=dates.optimistic_ship,
        slack_days=dates.slack,
        optimistic_slack_days=dates.optimistic_slack,
        window_closed=None if dates.slack is None else closed,
        days_closed=-dates.slack if closed and dates.slack is not None else None,
        gated_by_drawings=gated,
        action_due_date=action_due,
        schedule_activity=link,
        cost_of_delay_per_day_usd=cost,
        inputs=plan.inputs,
    )
    if status is not EnvelopeStatus.ERROR:
        _check_ros_conflicts(records, plan)
        _check_quote_validity(quote, plan, today)
        if plan.handoffs:
            status = EnvelopeStatus.NEEDS_HUMAN
    if status is EnvelopeStatus.OK:
        _late_handoff(records.package_id, result, quote, plan, today)
    handoffs = [*_missing_handoffs(plan), *plan.handoffs]
    envelope = Envelope(
        tool=ToolName.COMPUTE_RELEASE_WINDOW,
        run_id=run_id or new_id(IdPrefix.RUN),
        as_of=records.as_of,
        project_id=records.project_id,
        package_id=records.package_id,
        synthetic_data=records.synthetic_data,
        status=status,
        confidence=0.0 if status is EnvelopeStatus.ERROR else _confidence(plan),
        confidence_basis=_basis(plan, status),
        summary=_summary(records.package_id, result, handoffs, status, error, today),
        findings=plan.findings,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result=result.model_dump(mode="json"),
        warnings=plan.warnings,
    )
    elapsed = int((time.perf_counter() - started) * 1000)
    return envelope.model_copy(update={"timing_ms": elapsed})


# --- inputs ----------------------------------------------------------------------------


def _check_readiness(records: PackageRecords, readiness: Envelope | None, input_hash: str) -> None:
    if readiness is None:
        return
    if readiness.tool is not ToolName.CHECK_RELEASE_READINESS:
        raise WindowInputError(
            f"readiness must be a check_release_readiness envelope, not {readiness.tool.value}"
        )
    for name, theirs, ours in (
        ("project", readiness.project_id, records.project_id),
        ("package", readiness.package_id, records.package_id),
    ):
        if theirs is not None and _tag(theirs) != _tag(ours):
            raise WindowInputError(f"the readiness verdict is for {name} {theirs}, not {ours}")
    if (
        readiness.as_of != records.as_of
        or readiness.result.get("input_hash", input_hash) != input_hash
    ):
        raise WindowInputError(
            "The readiness verdict uses different assessment inputs. Rerun assess_package "
            f"for {records.project_id}/{records.package_id} with the current source files."
        )


def _tag(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _select_quote(records: PackageRecords, today: date, plan: _Plan) -> Quote | None:
    """The quote that governs: the package's only quote, or the latest of several.

    Quotes dated after ``as_of`` are not known yet. Several quotes that agree on every
    window input are one answer. Several that disagree need dates to pick the latest;
    without them a person must say which governs.
    """
    package = _tag(records.package_id)
    mine = [
        q
        for q in records.quotes
        if (q.package_tag is None or _tag(q.package_tag.value) == package)
        and (q.quote_date is None or q.quote_date.value <= today)
    ]
    if not mine:
        plan.lacking(
            "quote",
            _Missing(
                "quote",
                Role.BUYER,
                f"No supplier quote for {records.package_id} is on file",
                "The supplier's quote with its lead-time range, clock basis, week type and "
                "transit time",
                f"Please upload the supplier's current quote for {records.package_id}.",
            ),
            rule="lead_time",
        )
        return None
    if len({_quote_terms(q) for q in mine}) == 1:
        return max(mine, key=lambda q: q.quote_date.value if q.quote_date else date.min)
    dated = [q for q in mine if q.quote_date is not None]
    if len(dated) == len(mine):
        latest = max(q.quote_date.value for q in dated if q.quote_date is not None)
        newest = [q for q in dated if q.quote_date is not None and q.quote_date.value == latest]
        if len(newest) == 1:
            older = ", ".join(sorted(q.doc_id for q in mine if q is not newest[0]))
            plan.warnings.append(
                f"Quote {newest[0].doc_id} is the latest on file and is used; earlier "
                f"quotes with other terms are ignored: {older}."
            )
            return newest[0]
    plan.lacking(
        "quote",
        _Missing(
            "quote",
            Role.BUYER,
            f"{len(mine)} quotes for {records.package_id} give different lead-time terms, "
            "and their dates do not show which is the latest",
            "Written confirmation of which quote governs the order",
            "Which of the supplier's quotes for "
            f"{records.package_id} governs: " + ", ".join(sorted(q.doc_id for q in mine)) + "?",
        ),
        rule="lead_time",
        evidence=[e for q in mine for e in _quote_evidence(q)],
    )
    return None


def _quote_terms(quote: Quote) -> tuple[object, ...]:
    def value(grounded: object) -> object:
        return getattr(grounded, "value", None)

    return (
        value(quote.lead_time_min_weeks),
        value(quote.lead_time_max_weeks),
        value(quote.clock_basis),
        value(quote.week_type),
        value(quote.transit_days),
        value(quote.validity_date),
        tuple(quote.ambiguities),
    )


def _quote_evidence(quote: Quote) -> list[Evidence]:
    fields = (
        quote.lead_time_max_weeks,
        quote.lead_time_min_weeks,
        quote.quote_number,
        quote.validity_date,
    )
    return _unique([[f.evidence for f in fields if f is not None]])


def _ros_date(records: PackageRecords, plan: _Plan) -> date | None:
    package = _tag(records.package_id)
    linked = [
        a
        for a in records.schedule_activities
        if a.ros_date is not None
        and a.package_tag is not None
        and _tag(a.package_tag.value) == package
    ]
    if not linked:
        plan.lacking(
            "ros_date",
            _Missing(
                "ros_date",
                Role.SCHEDULER,
                f"The schedule gives no required-on-site date for {records.package_id}",
                f"The schedule activity or P&D log row that gives the ROS date for "
                f"{records.package_id}",
                f"What is the required-on-site date for {records.package_id}?",
            ),
            rule="ros",
        )
        return None
    dated = [(a.ros_date.value, a) for a in linked if a.ros_date is not None]
    earliest, activity = min(dated, key=lambda pair: (pair[0], pair[1].activity_code))
    others = sorted({d for d, _ in dated if d != earliest})
    if others:
        plan.warnings.append(
            f"The schedule gives {len(others) + 1} ROS dates for {records.package_id}; the "
            f"earliest, {earliest.isoformat()}, is used. Others: "
            + ", ".join(d.isoformat() for d in others)
            + "."
        )
    assert activity.ros_date is not None
    plan.given(
        "ros_date",
        earliest.isoformat(),
        InputSource.SCHEDULE,
        _unique([[a.ros_date.evidence] for _, a in dated if a.ros_date is not None]),
        rule="ros",
        detail=f"Required on site {_long(earliest)} (activity {activity.activity_code}).",
        confidence=activity.ros_date.confidence,
    )
    return earliest


def _check_ros_conflicts(records: PackageRecords, plan: _Plan) -> None:
    # The retained date citation identifies the activity even when another package
    # or another task in the same schedule uses the same activity code.
    dates = [e for i in plan.inputs if i.name == "ros_date" for e in i.evidence]
    for issue in records.issues:
        if (
            issue.field != "schedule.ros_date"
            or issue.reason != "conflicting"
            or not any(e in dates for e in issue.evidence)
        ):
            continue
        reason = issue.detail or f"The schedule gives conflicting dates for {records.package_id}"
        reason = reason.rstrip(".")
        plan.findings.append(
            Finding(
                rule="ros",
                status=RuleStatus.UNRESOLVED,
                code="ros_date_conflict",
                detail=reason + ".",
                evidence=list(issue.evidence),
            )
        )
        plan.handoffs.append(
            Handoff(
                role=Role.SCHEDULER,
                reason=reason,
                evidence_needed=f"The current schedule activity confirming the required-on-site "
                f"date for {records.package_id} and superseding the conflicting exports",
                rule="ros",
            )
        )


def _lead_time(quote: Quote | None, plan: _Plan) -> tuple[Decimal | None, Decimal] | None:
    if quote is None:
        return None
    high, low = quote.lead_time_max_weeks, quote.lead_time_min_weeks
    if high is None:
        plan.lacking(
            "lead_time",
            _Missing(
                "lead_time",
                Role.SUPPLIER,
                "The quote states no maximum lead time",
                "the lead time in weeks",
                "What is the lead time in weeks, as a range if it varies?",
            ),
            rule="lead_time",
            evidence=_quote_evidence(quote),
        )
        return None
    if low is not None and low.value > high.value:
        plan.lacking(
            "lead_time",
            _Missing(
                "lead_time",
                Role.SUPPLIER,
                f"The quote's shortest lead time, {low.value} weeks, is longer than its "
                f"longest, {high.value} weeks",
                "a corrected lead-time range",
                f"Please confirm the lead-time range: is it {high.value} to {low.value} weeks?",
            ),
            rule="lead_time",
            evidence=_unique([[low.evidence, high.evidence]]),
        )
        return None
    if low is None:
        plan.warnings.append(
            "The quote gives one lead time and no range, so no optimistic date is computed."
        )
    shown = f"{_text(low.value)}-{_text(high.value)}" if low is not None else _text(high.value)
    plan.given(
        "lead_time",
        f"{shown} weeks",
        InputSource.QUOTE,
        _unique([[high.evidence], [low.evidence] if low is not None else []]),
        rule="lead_time",
        detail=f"Lead time {shown} weeks, from quote {_quote_name(quote)}.",
        confidence=min(high.confidence, low.confidence if low is not None else 1.0),
    )
    return (low.value if low is not None else None, high.value)


def _clock_basis(quote: Quote | None, plan: _Plan) -> ClockBasis | None:
    if quote is None:
        return None
    stated = quote.clock_basis
    if quote.ambiguities or stated is None or stated.value is ClockBasis.UNSTATED:
        reason = (
            "The quote's lead-time wording is ambiguous: " + "; ".join(quote.ambiguities)
            if quote.ambiguities
            else "The quote does not state what starts the lead-time clock"
        )
        plan.lacking(
            "clock_basis",
            _Missing("clock_basis", Role.SUPPLIER, reason, "what starts the lead-time clock", None),
            rule="clock_basis",
            evidence=[stated.evidence] if stated is not None else _quote_evidence(quote),
        )
        return None
    plan.given(
        "clock_basis",
        stated.value.value,
        InputSource.QUOTE,
        [stated.evidence],
        rule="clock_basis",
        detail=f"The lead-time clock runs {_basis_words(stated.value)}.",
        confidence=stated.confidence,
    )
    return stated.value


def _week_type(quote: Quote | None, policy: Policy, plan: _Plan) -> WeekType | None:
    if quote is None:
        return None
    stated = quote.week_type
    if stated is not None and stated.value is not WeekType.UNSTATED and not quote.ambiguities:
        plan.given(
            "week_type",
            stated.value.value,
            InputSource.QUOTE,
            [stated.evidence],
            rule="week_type",
            detail=f"Lead time counted in {stated.value.value} weeks, as the quote states.",
            confidence=stated.confidence,
        )
        return stated.value
    default = policy.window.week_type_when_unstated
    if default is not None and not quote.ambiguities:
        plan.given(
            "week_type",
            default.value,
            InputSource.ASSUMPTION,
            [
                policy.cite(
                    "window.week_type_when_unstated",
                    f"week_type_when_unstated: {default.value}",
                    assumption=True,
                )
            ],
            rule="week_type",
            detail=f"The quote does not say; the policy default of {default.value} weeks "
            "is assumed.",
        )
        plan.warnings.append(
            f"Week type assumed from policy ({default.value}); the quote does not state it."
        )
        return default
    plan.lacking(
        "week_type",
        _Missing(
            "week_type",
            Role.SUPPLIER,
            "The quote does not say whether the lead time is in calendar or working weeks",
            "whether the lead time is in calendar weeks or working weeks",
        ),
        rule="week_type",
        evidence=[stated.evidence] if stated is not None else _quote_evidence(quote),
    )
    return None


def _transit(quote: Quote | None, policy: Policy, plan: _Plan) -> tuple[int | None, TransitSource]:
    if quote is None:
        return None, TransitSource.UNKNOWN
    stated = quote.transit_days
    if stated is not None:
        plan.given(
            "transit",
            f"{stated.value} days",
            InputSource.QUOTE,
            [stated.evidence],
            rule="transit",
            detail=f"{stated.value} calendar days of transit, from the quote.",
            confidence=stated.confidence,
        )
        return stated.value, TransitSource.QUOTE
    default = policy.window.default_transit_days
    if default is not None:
        plan.given(
            "transit",
            f"{default} days",
            InputSource.ASSUMPTION,
            [
                policy.cite(
                    "window.default_transit_days",
                    f"default_transit_days: {default}",
                    assumption=True,
                )
            ],
            rule="transit",
            detail=f"The quote gives no transit time; the policy default of {default} days "
            "is assumed.",
        )
        plan.warnings.append(
            f"Transit assumed from policy ({default} days); the quote does not state it."
        )
        return default, TransitSource.POLICY_DEFAULT
    plan.lacking(
        "transit",
        _Missing(
            "transit",
            Role.SUPPLIER,
            "The quote gives no transit time and the policy has no default",
            "the transit time from the factory to site",
        ),
        rule="transit",
    )
    return None, TransitSource.UNKNOWN


def _calendars(policy: Policy, plan: _Plan) -> None:
    factory, site = policy.window.factory_calendar, policy.window.site_calendar
    plan.findings.append(
        Finding(
            rule="calendars",
            status=RuleStatus.PASS,
            detail=f"Factory dates on the {factory.name} calendar, site dates on the "
            f"{site.name} calendar.",
            evidence=[
                policy.cite("window.factory_calendar", f"name: {factory.name}"),
                policy.cite("window.site_calendar", f"name: {site.name}"),
            ],
        )
    )


def _schedule_link(
    records: PackageRecords, site: WorkCalendar, today: date, plan: _Plan
) -> ScheduleLink | None:
    """The package's schedule activity with the least total float, for priority ranking.

    Printed float is used when the schedule prints it; otherwise the critical path is
    computed over the whole schedule on the site calendar from ``as_of``.
    """
    package = _tag(records.package_id)
    mine = sorted(
        (
            a
            for a in records.schedule_activities
            if a.package_tag is not None and _tag(a.package_tag.value) == package
        ),
        key=lambda a: a.activity_code,
    )
    if not mine:
        return None
    computed: dict[str, int] = {}
    if any(a.total_float_days is None for a in mine):
        cpm = critical_path(records.schedule_activities, site, today)
        computed = {a.activity_code: a.computed_total_float_days for a in cpm.activities}
        plan.warnings += [f"Schedule: {issue.detail}" for issue in cpm.issues]
    links: list[ScheduleLink] = []
    for activity in mine:
        printed = activity.total_float_days
        days = printed.value if printed is not None else computed.get(activity.activity_code)
        source = None
        if printed is not None:
            source = "printed"
        elif days is not None:
            source = "computed"
        critical = activity.critical
        if critical is None and days is not None:
            critical = days <= 0
        links.append(
            ScheduleLink(
                activity_code=activity.activity_code,
                total_float_days=days,
                float_source=source,
                critical=critical,
                evidence=[printed.evidence if printed is not None else activity.name.evidence],
            )
        )
    known = [k for k in links if k.total_float_days is not None]
    chosen = min(known, key=lambda k: k.total_float_days or 0) if known else links[0]
    shown = None if chosen.total_float_days is None else f"{chosen.total_float_days} days"
    plan.inputs.append(
        WindowInput(
            name="total_float",
            value=shown,
            source=InputSource.SCHEDULE if chosen.float_source else InputSource.MISSING,
            evidence=chosen.evidence,
        )
    )
    return chosen


def _cost_of_delay(package: str, policy: Policy, plan: _Plan) -> Decimal | None:
    cost = policy.priority.cost_of_delay(package)
    if cost is None:
        return None
    path = "priority.cost_of_delay_per_day_usd"
    if package in policy.priority.by_package_usd:
        path = f"priority.by_package_usd.{package}"
    plan.inputs.append(
        WindowInput(
            name="cost_of_delay_per_day_usd",
            value=str(cost),
            source=InputSource.POLICY,
            evidence=[policy.cite(path, f"{path.rsplit('.', 1)[-1]}: {cost}")],
        )
    )
    return cost


def _supplier_handoff(quote: Quote | None, plan: _Plan) -> None:
    """Merge every gap the supplier must fill into one question, as one hand-off."""
    asks = [m for m in plan.missing if m.role is Role.SUPPLIER]
    if not asks or quote is None:
        return
    plan.missing = [m for m in plan.missing if m.role is not Role.SUPPLIER]
    weeks = _weeks_words(quote)
    parts: list[str] = []
    names = {m.name for m in asks}
    if "lead_time" in names:
        parts += [m.question for m in asks if m.name == "lead_time" and m.question]
    if "clock_basis" in names:
        parts.append(
            f"Does the {weeks} lead time run from receipt of order, from drawing approval, "
            "or from release to manufacture?"
        )
    if "week_type" in names:
        parts.append(f"Are the {weeks} calendar weeks or working weeks?")
    if "transit" in names:
        parts.append(
            "What transit time, in calendar days, should we plan from your factory to site?"
        )
    question = quote.supplier_question or " ".join(parts)
    named = f"For quote {quote.quote_number.value}: " if quote.quote_number else ""
    plan.missing.insert(
        0,
        _Missing(
            "supplier",
            Role.SUPPLIER,
            "; ".join(m.reason for m in asks),
            "A written quote revision or confirmation that states "
            + _join([m.evidence_needed for m in asks]),
            named + question if quote.supplier_question is None else question,
        ),
    )


# --- dates -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _Steps:
    factory: WorkCalendar
    site: WorkCalendar
    week_type: WeekType
    lead: tuple[Decimal | None, Decimal]
    latest_ship: date
    today: date

    def back(self, weeks: Decimal | None) -> date | None:
        """The latest clock start for the lead time to run out by the latest ship date."""
        if weeks is None:
            return None
        start = self.factory.subtract_weeks(self.latest_ship, weeks, self.week_type)
        if isinstance(start, BasisNeeded):  # pragma: no cover - week type checked first
            raise AssertionError("week type was checked before the dates")
        return self.factory.roll_back(start)

    def forward(self, start: date, weeks: Decimal | None) -> date | None:
        """When a lead time that started on ``start`` runs out, on a factory workday."""
        if weeks is None:
            return None
        end = self.factory.add_weeks(start, weeks, self.week_type)
        if isinstance(end, BasisNeeded):  # pragma: no cover - week type checked first
            raise AssertionError("week type was checked before the dates")
        return self.factory.roll_forward(end)

    def deadline(self, binding: BindingEvent, review_cycle: int = 0) -> _Dates:
        latest = self.back(self.lead[1])
        optimistic = self.back(self.lead[0])
        assert latest is not None
        if review_cycle:
            latest = self.site.roll_back(_shift(latest, -review_cycle))
            if optimistic is not None:
                optimistic = self.site.roll_back(_shift(optimistic, -review_cycle))
        return _Dates(
            binding=binding,
            latest_release=latest,
            optimistic_release=optimistic,
            slack=(latest - self.today).days,
            optimistic_slack=None if optimistic is None else (optimistic - self.today).days,
        )

    def running(self, start: date) -> _Dates:
        expected = self.forward(start, self.lead[1])
        optimistic = self.forward(start, self.lead[0])
        assert expected is not None
        return _Dates(
            binding=BindingEvent.CLOCK_RUNNING,
            clock_start=start,
            expected_ship=expected,
            optimistic_ship=optimistic,
            slack=(self.latest_ship - expected).days,
            optimistic_slack=None if optimistic is None else (self.latest_ship - optimistic).days,
        )


def _from_approval(
    records: PackageRecords,
    policy: Policy,
    readiness: Envelope | None,
    steps: _Steps,
    plan: _Plan,
    today: date,
) -> tuple[_Dates, int | None]:
    """Dates for a quote whose clock starts at drawing approval, and the review cycle
    subtracted or held in reserve (``None`` when no resubmittal can be needed)."""
    cycle = policy.window.review_cycle_days
    approval = steps.back(steps.lead[1])
    assert approval is not None
    status, behind = (
        (ApprovalStatus.UNKNOWN, []) if readiness is None else _approval_status(readiness)
    )
    if readiness is not None:
        plan.given(
            "approval_status",
            status.value,
            InputSource.READINESS,
            _unique([[_readiness_input(readiness)], *[f.evidence for f in behind]]),
            rule="approval",
            detail=_approval_detail(status, behind),
        )
    resubmittal = steps.site.roll_back(_shift(approval, -cycle))
    match status:
        case ApprovalStatus.RESUBMITTAL_REQUIRED:
            plan.findings.append(
                Finding(
                    rule="review_cycle",
                    status=RuleStatus.PASS,
                    detail=f"A resubmittal is still needed, so one {cycle}-day review cycle "
                    "comes off the approval deadline.",
                    evidence=[
                        policy.cite("window.review_cycle_days", f"review_cycle_days: {cycle}")
                    ],
                )
            )
            dates = steps.deadline(BindingEvent.RESUBMITTAL, review_cycle=cycle)
            return replace(dates, latest_approval=approval, latest_resubmittal=resubmittal), cycle
        case ApprovalStatus.APPROVED:
            approved = _approval_date(records, policy, plan, today)
            if approved is None:
                return _Dates(latest_approval=approval), None
            return replace(steps.running(approved), latest_approval=approval), None
        case ApprovalStatus.UNKNOWN:
            plan.warnings.append(
                "No readiness verdict was supplied, so whether a resubmittal is needed is "
                f"unknown. If one is, the binding date moves {cycle} days earlier, to "
                f"{resubmittal.isoformat()}."
            )
            dates = steps.deadline(BindingEvent.DRAWING_APPROVAL)
            return replace(dates, latest_approval=approval, latest_resubmittal=resubmittal), cycle
        case ApprovalStatus.PENDING:
            dates = steps.deadline(BindingEvent.DRAWING_APPROVAL)
            return replace(dates, latest_approval=approval), None


def _approval_status(readiness: Envelope) -> tuple[ApprovalStatus, list[Finding]]:
    failing = [
        f
        for f in readiness.findings
        if _family(f.rule) in RESUBMITTAL_RULES and f.status is RuleStatus.FAIL
    ]
    if failing:
        return ApprovalStatus.RESUBMITTAL_REQUIRED, failing
    open_ = [
        f
        for f in readiness.findings
        if _family(f.rule) in APPROVAL_RULES and f.status is not RuleStatus.PASS
    ]
    approved = [
        f for f in readiness.findings if _family(f.rule) == "R3" and f.status is RuleStatus.PASS
    ]
    if approved and not open_:
        return ApprovalStatus.APPROVED, approved
    return ApprovalStatus.PENDING, open_


def _approval_detail(status: ApprovalStatus, behind: list[Finding]) -> str:
    rules = ", ".join(sorted({f.rule for f in behind})) or "none"
    match status:
        case ApprovalStatus.RESUBMITTAL_REQUIRED:
            return f"The readiness verdict fails {rules}, so a resubmittal is still needed."
        case ApprovalStatus.APPROVED:
            return "The readiness verdict shows the drawings approved (R3 passes, nothing open)."
        case _:
            return f"The readiness verdict leaves the approval open ({rules})."


def _readiness_input(readiness: Envelope) -> Evidence:
    return Evidence(
        kind=EvidenceKind.INPUT,
        source=f"check_release_readiness {readiness.run_id}",
        quote=f"status: {readiness.status.value}",
    )


def _approval_date(
    records: PackageRecords, policy: Policy, plan: _Plan, today: date
) -> date | None:
    """The date of the latest approving stamp: the clock starts then (the latest is the
    conservative choice when several stamps approve)."""
    permits = {Disposition.APPROVED, Disposition.APPROVED_AS_NOTED}
    if policy.approvals.for_record_only_permits_release:
        permits.add(Disposition.FOR_RECORD_ONLY)
    stamps = [
        s
        for s in records.stamps
        if s.disposition is not None
        and s.disposition.value in permits
        and s.readability is not Readability.UNREADABLE
        and s.stamp_date is not None
        and s.stamp_date.value <= today
    ]
    if not stamps:
        plan.lacking(
            "approval_date",
            _Missing(
                "approval_date",
                Role.DOCUMENT_CONTROLLER,
                "The drawings count as approved, but no readable approving stamp gives the "
                "approval date that starts the lead-time clock",
                "The stamped transmittal or review stamp that shows the approval date",
                f"On what date were the {records.package_id} drawings approved?",
            ),
            rule="approval",
        )
        return None
    stamp = max(stamps, key=lambda s: s.stamp_date.value if s.stamp_date else date.min)
    assert stamp.stamp_date is not None
    assert stamp.disposition is not None
    plan.given(
        "clock_start",
        stamp.stamp_date.value.isoformat(),
        InputSource.STAMP,
        _unique([[stamp.disposition.evidence, stamp.stamp_date.evidence]]),
        rule="approval",
        detail=f"Drawings approved on {_long(stamp.stamp_date.value)} "
        f"({stamp.disposition.value.value}); the lead-time clock started then.",
        confidence=min(stamp.stamp_date.confidence, stamp.disposition.confidence),
    )
    return stamp.stamp_date.value


def _from_order(
    records: PackageRecords,
    readiness: Envelope | None,
    steps: _Steps,
    plan: _Plan,
    today: date,
) -> tuple[_Dates, bool | None]:
    gated = None
    if readiness is not None:
        gated = readiness.status not in (EnvelopeStatus.READY, EnvelopeStatus.READY_PARTIAL)
        if gated:
            plan.warnings.append(
                f"Release is still gated by drawings (readiness: {readiness.status.value}). "
                "The order-based ship date holds only if the supplier's lead time already "
                "allows for the open approval."
            )
    orders = [
        r
        for r in records.po_revisions
        if r.executed is not None
        and r.executed.value
        and r.revision_date is not None
        and r.revision_date.value <= today
    ]
    if not orders:
        plan.warnings.append(
            "No executed purchase order with a date is on file, so the window gives the "
            "latest date to place the order."
        )
        return steps.deadline(BindingEvent.PURCHASE_ORDER), gated
    order = max(orders, key=lambda r: r.revision_date.value if r.revision_date else date.min)
    assert order.revision_date is not None
    assert order.executed is not None
    plan.given(
        "clock_start",
        order.revision_date.value.isoformat(),
        InputSource.PURCHASE_ORDER,
        _unique([[order.revision_date.evidence, order.executed.evidence]]),
        rule="order_date",
        detail=f"The clock runs from receipt of order: {order.po_number.value} revision "
        f"{order.revision.value}, executed and dated {_long(order.revision_date.value)}, the "
        "latest executed revision on file.",
        confidence=min(order.revision_date.confidence, order.executed.confidence),
    )
    return steps.running(order.revision_date.value), gated


def _action_due(dates: _Dates, site: WorkCalendar, lead_days: int, today: date) -> date | None:
    if dates.latest_release is None:
        return None
    due = site.add_workdays(dates.latest_release, -lead_days)
    return max(due, today)


# --- hand-offs, confidence and wording --------------------------------------------------


def _missing_handoffs(plan: _Plan) -> list[Handoff]:
    return [
        Handoff(
            role=m.role,
            reason=m.reason,
            evidence_needed=m.evidence_needed,
            question=m.question,
        )
        for m in plan.missing
    ]


def _late_handoff(
    package: str, result: ReleaseWindowResult, quote: Quote | None, plan: _Plan, today: date
) -> None:
    if not result.window_closed or result.days_closed is None:
        return
    ship = result.latest_ship
    assert ship is not None
    if result.binding_event is BindingEvent.CLOCK_RUNNING:
        reason = (
            f"At the longest quoted lead time {package} ships {result.days_closed} days after "
            f"the latest ship date, {_long(ship)}"
        )
    else:
        assert result.binding_event is not None
        assert result.latest_release is not None
        label = BINDING_LABELS[result.binding_event]
        reason = (
            f"The conservative window closed: the {label} was {_long(result.latest_release)}, "
            f"{result.days_closed} days before {_long(today)}"
        )
    still = ""
    if (
        result.binding_event in BINDING_LABELS
        and result.optimistic_release is not None
        and result.optimistic_slack_days is not None
        and result.optimistic_slack_days >= 0
    ):
        assert result.binding_event is not None
        still = (
            "; the shortest quoted lead time still works if the "
            f"{BINDING_LABELS[result.binding_event]} is {_long(result.optimistic_release)} "
            "or earlier"
        )
    plan.handoffs.append(
        Handoff(
            role=Role.BUYER,
            reason=reason + still,
            evidence_needed=f"Written confirmation from the supplier that {package} can leave "
            f"the factory by {ship.isoformat()}, or a revised required-on-site date",
            question=f"Can {package} still leave your factory by {ship.isoformat()} if we act "
            f"today{_quote_ref(quote)}?",
            due_date=today,
        )
    )


def _check_quote_validity(quote: Quote | None, plan: _Plan, today: date) -> None:
    if quote is None:
        return
    validity = quote.validity_date
    if validity is None:
        code = "quote_unconfirmed"
        reason = f"Quote {_quote_name(quote)} gives no confirmed validity date for its lead time"
        evidence = _quote_evidence(quote)
    elif validity.value < today:
        code = "quote_expired"
        reason = (
            f"Quote {_quote_name(quote)} was valid until {_long(validity.value)}, so its lead time "
            "is no longer confirmed"
        )
        evidence = [validity.evidence]
    else:
        return
    plan.findings.append(
        Finding(
            rule=QUOTE_VALIDITY_RULE,
            status=RuleStatus.UNRESOLVED,
            detail=reason + ".",
            code=code,
            evidence=evidence,
        )
    )
    plan.warnings.append(reason + ".")
    plan.handoffs.append(
        Handoff(
            role=Role.BUYER,
            reason=reason,
            evidence_needed="Written supplier confirmation of the current lead time and validity",
            question=f"Is the {_weeks_words(quote)} lead time in quote {_quote_name(quote)} "
            "still valid?",
            rule=QUOTE_VALIDITY_RULE,
            due_date=today,
        )
    )


def _confidence(plan: _Plan) -> float:
    """Grounding floor of the values used, scaled by the share of inputs that came from
    documents rather than policy defaults or nowhere."""
    floor = min(plan.grounding, default=0.0)
    documented = sum(1 for name in DOCUMENT_INPUTS if name in plan.documented)
    return round(floor * documented / len(DOCUMENT_INPUTS), 2)


def _basis(plan: _Plan, status: EnvelopeStatus) -> list[str]:
    basis = ["deterministic_date_arithmetic", "grounding_floor", "document_completeness"]
    if any(i.source is InputSource.ASSUMPTION for i in plan.inputs):
        basis.append("policy_assumption")
    if status is EnvelopeStatus.NEEDS_HUMAN:
        basis.append("abstained")
    return basis


def _summary(
    package: str,
    result: ReleaseWindowResult,
    handoffs: list[Handoff],
    status: EnvelopeStatus,
    error: str | None,
    today: date,
) -> str:
    if status is EnvelopeStatus.NEEDS_HUMAN:
        if result.slack_days is not None:
            estimate = (
                f"expected ship date {_long(result.expected_ship)}"
                if result.binding_event is BindingEvent.CLOCK_RUNNING
                else f"deadline {_long(result.latest_release)}"
            )
            return f"Provisional {estimate} for {package}. {handoffs[0].reason}."
        return f"No release window for {package} yet: {handoffs[0].reason}."
    if status is EnvelopeStatus.ERROR:
        return f"The release window for {package} could not be computed: {error}."
    slack = result.slack_days
    assert slack is not None
    if result.binding_event is BindingEvent.CLOCK_RUNNING:
        assert result.clock_start is not None
        assert result.expected_ship is not None
        side = "before" if slack >= 0 else "after"
        return (
            f"The lead-time clock for {package} started on {_long(result.clock_start)}. At the "
            f"longest lead time it ships {_long(result.expected_ship)}, {abs(slack)} "
            f"{_days(slack)} {side} the latest ship date, {_long(result.latest_ship)}."
        )
    assert result.binding_event is not None
    assert result.latest_release is not None
    label = BINDING_LABELS[result.binding_event]
    if slack >= 0:
        text = (
            f"{label.capitalize()} for {package} is {_long(result.latest_release)}, "
            f"{slack} {_days(slack)} after {_long(today)}."
        )
    else:
        text = (
            f"The conservative window for {package} closed on {_long(result.latest_release)}, "
            f"{-slack} {_days(slack)} before {_long(today)}."
        )
        if result.optimistic_slack_days is not None and result.optimistic_slack_days >= 0:
            text += f" The optimistic {label}, {_long(result.optimistic_release)}, is still open."
    return text


# --- small helpers ---------------------------------------------------------------------


def _family(rule: str) -> str:
    return rule.split(".", 1)[0]


def _shift(day: date, days: int) -> date:
    try:
        return day + timedelta(days=days)
    except OverflowError as exc:
        raise CalendarError(
            f"{day.isoformat()} shifted by {days} days is outside the supported date range"
        ) from exc


def _unique(groups: list[list[Evidence]]) -> list[Evidence]:
    seen: list[Evidence] = []
    for group in groups:
        seen += [e for e in group if e not in seen]
    return seen


def _weeks_pair(lead: tuple[Decimal | None, Decimal] | None) -> list[int | float] | None:
    if lead is None:
        return None
    low, high = lead
    return [_number(low if low is not None else high), _number(high)]


def _number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _text(value: Decimal) -> str:
    return str(_number(value))


def _weeks_words(quote: Quote) -> str:
    high, low = quote.lead_time_max_weeks, quote.lead_time_min_weeks
    if high is None:
        return "quoted"
    if low is None or low.value == high.value:
        return f"{_text(high.value)}-week"
    return f"{_text(low.value)}-{_text(high.value)} week"


def _quote_name(quote: Quote) -> str:
    return quote.quote_number.value if quote.quote_number else quote.doc_id


def _quote_ref(quote: Quote | None) -> str:
    return f" (quote {_quote_name(quote)})" if quote is not None else ""


def _basis_words(basis: ClockBasis) -> str:
    return {
        ClockBasis.FROM_RELEASE: "from release to manufacture",
        ClockBasis.FROM_DRAWING_APPROVAL: "from drawing approval",
        ClockBasis.ARO: "from receipt of order",
        ClockBasis.UNSTATED: "from an unstated event",
    }[basis]


def _join(items: list[str]) -> str:
    items = list(dict.fromkeys(items))
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _long(day: date | None) -> str:
    return "an unknown date" if day is None else f"{day.day} {day.strftime('%B %Y')}"


def _days(count: int) -> str:
    return "day" if abs(count) == 1 else "days"


__all__ = [
    "APPROVAL_RULES",
    "RESUBMITTAL_RULES",
    "WindowInputError",
    "compute_release_window",
]
