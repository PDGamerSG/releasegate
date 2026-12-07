"""compute_release_window: hand-calculated cases from SPEC §7.1 on the Alpha policy.

Alpha policy: 14-day site buffer, 10-day default transit (an assumption), 14-day review
cycle, actions due 2 site workdays early. Factory works Monday to Friday and closes on
25 Dec 2026, 1 Jan, 26 Jan, 31 May and 5 Jul 2027; the site works Monday to Saturday and
closes on 25 Dec 2026, 1 Jan and 26 Jan 2027. ``as_of`` is Monday 7 December 2026, IST.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from releasegate_core.enums import (
    ClockBasis,
    EnvelopeStatus,
    EvidenceKind,
    Role,
    RuleStatus,
    ToolName,
    WeekType,
)
from releasegate_core.records import ActivityLink, ScheduleActivity
from releasegate_core.release_window import ReleaseWindowResult
from releasegate_schedule.calendars import WorkCalendar
from releasegate_schedule.critical_path import critical_path
from releasegate_schedule.window import WindowInputError, compute_release_window

from .conftest import ALPHA_POLICY, g, po, quote, readiness, records, ros_activity, stamp

SITE = WorkCalendar.from_policy(ALPHA_POLICY.window.site_calendar)


def window(*args: object, **kwargs: object) -> ReleaseWindowResult:
    envelope = compute_release_window(*args, **kwargs)  # type: ignore[arg-type]
    return ReleaseWindowResult.model_validate(envelope.result)


# --- from_release: the three Alpha packages with a computable window -------------------


def test_swgr_a_latest_and_optimistic_release() -> None:
    envelope = compute_release_window(records(quote()), ALPHA_POLICY)
    assert envelope.tool is ToolName.COMPUTE_RELEASE_WINDOW
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.handoff is None
    result = envelope.result
    # 2027-11-15 - 14 = 2027-11-01 (Mon); - 12 = 2027-10-20 (Wed); - 308 = 2026-12-16.
    assert result["latest_arrival"] == "2027-11-01"
    assert result["latest_ship"] == "2027-10-20"
    assert result["latest_release"] == "2026-12-16"
    assert result["optimistic_release"] == "2027-01-27"
    assert result["slack_days"] == 9
    assert result["optimistic_slack_days"] == 51
    assert result["window_closed"] is False
    assert result["binding_event"] == "release_to_manufacture"
    assert result["action_due_date"] == "2026-12-14"
    assert result["lead_time_weeks"] == [38, 44]
    assert result["transit_source"] == "quote"
    assert envelope.summary == (
        "Latest safe release for SWGR-A is 16 December 2026, 9 days after 7 December 2026."
    )


def test_gen_1_window_closed_six_days_ago() -> None:
    """Adversarial case 11: negative slack."""
    gen = quote(doc_id="quote-q-gn-5502", lead=("50", "56"), transit=14, package="GEN-1")
    envelope = compute_release_window(
        records(gen, ros=date(2028, 1, 25), package="GEN-1"), ALPHA_POLICY
    )
    result = envelope.result
    assert envelope.status is EnvelopeStatus.OK
    assert result["latest_release"] == "2026-12-01"
    assert result["optimistic_release"] == "2027-01-12"
    assert result["slack_days"] == -6
    assert result["window_closed"] is True
    assert result["days_closed"] == 6
    assert result["optimistic_slack_days"] == 36
    assert result["action_due_date"] == "2026-12-07"  # overdue, so due today
    assert "closed on 1 December 2026, 6 days before 7 December 2026" in envelope.summary
    assert "still open" in envelope.summary
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.BUYER
    assert envelope.handoff.due_date == date(2026, 12, 7)
    assert "2027-12-28" in envelope.handoff.evidence_needed


def test_ups_1_thirty_days_of_slack() -> None:
    ups = quote(doc_id="quote-q-ups-0418", lead=("24", "28"), transit=7, package="UPS-1")
    result = window(records(ups, ros=date(2027, 8, 11), package="UPS-1"), ALPHA_POLICY)
    assert result.latest_release == date(2027, 1, 6)
    assert result.optimistic_release == date(2027, 2, 3)
    assert (result.slack_days, result.optimistic_slack_days) == (30, 58)


# --- calendars ---------------------------------------------------------------------------


def test_working_weeks_count_factory_workdays_over_the_holidays() -> None:
    # ROS Fri 2027-01-29 - 14 = Fri 01-15; - 7 = Fri 01-08. Ten factory workdays back,
    # skipping 1 Jan and 25 Dec: 7, 6, 5, 4 Jan, 31, 30, 29, 28, 24, 23 Dec.
    working = quote(lead=("1", "2"), week_type=WeekType.WORKING, transit=7)
    result = window(records(working, ros=date(2027, 1, 29)), ALPHA_POLICY)
    assert result.latest_ship == date(2027, 1, 8)
    assert result.latest_release == date(2026, 12, 23)
    assert result.optimistic_release == date(2026, 12, 31)
    assert result.slack_days == 16


def test_release_on_a_factory_holiday_rolls_back() -> None:
    # Ship by Tue 2027-02-02; one calendar week earlier is 26 Jan, a factory holiday.
    one_week = quote(lead=("1", "1"), transit=7)
    result = window(records(one_week, ros=date(2027, 2, 23)), ALPHA_POLICY)
    assert result.latest_ship == date(2027, 2, 2)
    assert result.latest_release == date(2027, 1, 25)


def test_arrival_and_ship_dates_roll_back_to_workdays() -> None:
    # ROS Sun 2027-03-21 - 14 = Sun 03-07, so the site takes it Sat 03-06; - 7 = Sat 02-27,
    # so the factory ships Fri 02-26.
    one_week = quote(lead=("1", "1"), transit=7)
    result = window(records(one_week, ros=date(2027, 3, 21)), ALPHA_POLICY)
    assert result.latest_arrival == date(2027, 3, 6)
    assert result.latest_ship == date(2027, 2, 26)
    assert result.latest_release == date(2027, 2, 19)


def test_slack_counts_from_the_project_date_of_as_of() -> None:
    # 20:00 UTC on 6 Dec is already 7 Dec in Asia/Kolkata.
    late_evening = datetime(2026, 12, 6, 20, 0, tzinfo=UTC)
    result = window(records(quote(), as_of=late_evening), ALPHA_POLICY)
    assert result.as_of_date == date(2026, 12, 7)
    assert result.slack_days == 9


# --- from_drawing_approval ---------------------------------------------------------------

APPROVAL = quote(basis=ClockBasis.FROM_DRAWING_APPROVAL)


def test_approval_pending_makes_the_approval_deadline_binding() -> None:
    verdict = readiness(EnvelopeStatus.BLOCKED, ("R6",))
    envelope = compute_release_window(records(APPROVAL), ALPHA_POLICY, readiness=verdict)
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert result.approval_status == "pending"
    assert result.binding_event == "drawing_approval"
    assert result.latest_approval == result.latest_release == date(2026, 12, 16)
    assert result.latest_resubmittal is None
    assert result.slack_days == 9
    approval = next(f for f in envelope.findings if f.rule == "approval")
    assert any(e.kind is EvidenceKind.INPUT for e in approval.evidence)


def test_a_needed_resubmittal_takes_one_review_cycle_off() -> None:
    verdict = readiness(EnvelopeStatus.BLOCKED, ("R5",))
    envelope = compute_release_window(records(APPROVAL), ALPHA_POLICY, readiness=verdict)
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert result.approval_status == "resubmittal_required"
    assert result.binding_event == "resubmittal"
    assert result.review_cycle_days == 14
    assert result.latest_approval == date(2026, 12, 16)
    # 2026-12-16 - 14 = 2026-12-02, already closed; 2027-01-27 - 14 = 2027-01-13.
    assert result.latest_release == result.latest_resubmittal == date(2026, 12, 2)
    assert result.optimistic_release == date(2027, 1, 13)
    assert (result.slack_days, result.days_closed) == (-5, 5)
    cycle = next(f for f in envelope.findings if f.rule == "review_cycle")
    assert cycle.evidence[0].kind is EvidenceKind.POLICY
    assert "window.review_cycle_days" in (cycle.evidence[0].source or "")


def test_without_a_verdict_the_resubmittal_date_is_reported_not_assumed() -> None:
    envelope = compute_release_window(records(APPROVAL), ALPHA_POLICY)
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert result.approval_status == "unknown"
    assert result.latest_release == date(2026, 12, 16)
    assert result.latest_resubmittal == date(2026, 12, 2)
    assert any("resubmittal is needed is unknown" in w for w in envelope.warnings)


def test_approved_drawings_start_the_clock_on_the_stamp_date() -> None:
    approved = records(APPROVAL, stamps=(stamp(date(2026, 8, 14)),))
    envelope = compute_release_window(
        approved, ALPHA_POLICY, readiness=readiness(EnvelopeStatus.READY)
    )
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert envelope.status is EnvelopeStatus.OK
    assert result.approval_status == "approved"
    assert result.binding_event == "clock_running"
    assert result.clock_start == date(2026, 8, 14)
    assert result.expected_ship == date(2027, 6, 18)  # + 308 days
    assert result.optimistic_ship == date(2027, 5, 7)  # + 266 days
    assert result.slack_days == (date(2027, 10, 20) - date(2027, 6, 18)).days == 124
    assert result.optimistic_slack_days == 166
    assert result.latest_release is None
    assert result.action_due_date is None


def test_approved_without_a_stamp_date_needs_the_document_controller() -> None:
    envelope = compute_release_window(
        records(APPROVAL), ALPHA_POLICY, readiness=readiness(EnvelopeStatus.READY)
    )
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.DOCUMENT_CONTROLLER


# --- ARO -----------------------------------------------------------------------------


def test_aro_compares_the_order_based_ship_date_with_ros() -> None:
    aro = records(
        quote(basis=ClockBasis.ARO),
        pos=(po(date(2026, 5, 4), "0"), po(date(2026, 10, 19), "3")),
    )
    envelope = compute_release_window(
        aro, ALPHA_POLICY, readiness=readiness(EnvelopeStatus.BLOCKED, ("R5",))
    )
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert result.binding_event == "clock_running"
    assert result.clock_start == date(2026, 10, 19)  # latest executed revision
    assert result.expected_ship == date(2027, 8, 23)
    assert result.slack_days == 58
    assert result.gated_by_drawings is True
    assert any("gated by drawings" in w for w in envelope.warnings)
    order = next(f for f in envelope.findings if f.rule == "order_date")
    assert order.evidence[0].doc_id == "po-alpha-1001-r3"


def test_aro_ignores_unexecuted_revisions() -> None:
    aro = records(
        quote(basis=ClockBasis.ARO),
        pos=(po(date(2026, 5, 4), "0"), po(date(2026, 10, 19), "3", executed=False)),
    )
    result = window(aro, ALPHA_POLICY)
    assert result.clock_start == date(2026, 5, 4)
    assert result.gated_by_drawings is None


def test_aro_with_no_order_gives_the_latest_order_date() -> None:
    envelope = compute_release_window(records(quote(basis=ClockBasis.ARO)), ALPHA_POLICY)
    result = ReleaseWindowResult.model_validate(envelope.result)
    assert result.binding_event == "purchase_order"
    assert result.latest_release == date(2026, 12, 16)
    assert envelope.summary.startswith("Latest order date for SWGR-A is 16 December 2026")


# --- the missing basis: adversarial case 8 ---------------------------------------------


def test_unstated_clock_basis_and_week_type_ask_the_supplier_one_question() -> None:
    xfmr = quote(
        doc_id="quote-q-7731",
        lead=("30", "36"),
        basis=None,
        week_type=None,
        transit=None,
        package="XFMR-2",
        number="Q-7731",
    )
    envelope = compute_release_window(
        records(xfmr, ros=date(2027, 9, 15), package="XFMR-2"), ALPHA_POLICY
    )
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    result = envelope.result
    assert result["latest_release"] is None
    assert result["slack_days"] is None
    assert result["clock_basis"] == "unstated"
    assert result["week_type"] == "unstated"
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.SUPPLIER
    question = envelope.handoff.question or ""
    assert question.startswith("For quote Q-7731:")
    assert "30-36 week lead time run from receipt of order" in question
    assert "calendar weeks or working weeks" in question
    assert len(envelope.handoffs) == 1
    unresolved = {f.rule for f in envelope.findings if f.status is RuleStatus.UNRESOLVED}
    assert unresolved == {"clock_basis", "week_type"}
    # Transit came from the policy default, labeled as an assumption.
    transit = next(f for f in envelope.findings if f.rule == "transit")
    assert transit.evidence[0].kind is EvidenceKind.ASSUMPTION
    assert result["transit_source"] == "policy_default"
    assert 0 < envelope.confidence < 1


def test_an_ambiguous_quote_is_never_given_a_basis() -> None:
    vague = quote(
        ambiguities=("'weeks after approval' may mean drawing approval or release",),
    )
    supplier = vague.model_copy(update={"supplier_question": "Which approval starts the clock?"})
    envelope = compute_release_window(records(supplier), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.question == "Which approval starts the clock?"
    assert "ambiguous" in envelope.handoff.reason


def test_a_policy_week_type_is_used_only_as_a_labeled_assumption() -> None:
    policy = ALPHA_POLICY.model_copy(
        update={
            "window": ALPHA_POLICY.window.model_copy(
                update={"week_type_when_unstated": WeekType.CALENDAR}
            )
        }
    )
    envelope = compute_release_window(records(quote(week_type=None)), policy)
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.result["latest_release"] == "2026-12-16"
    week = next(f for f in envelope.findings if f.rule == "week_type")
    assert week.evidence[0].kind is EvidenceKind.ASSUMPTION
    assert "window.week_type_when_unstated" in (week.evidence[0].source or "")
    assert "policy_assumption" in envelope.confidence_basis
    sources = {i.name: i.source for i in ReleaseWindowResult.model_validate(envelope.result).inputs}
    assert sources["week_type"] == "assumption"


def test_without_a_week_type_and_no_policy_default_the_supplier_is_asked() -> None:
    envelope = compute_release_window(records(quote(week_type=WeekType.UNSTATED)), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert "Are the 38-44 week calendar weeks or working weeks?" in (
        envelope.handoff.question or ""
    )


def test_missing_transit_and_no_default_asks_the_supplier() -> None:
    policy = ALPHA_POLICY.model_copy(
        update={"window": ALPHA_POLICY.window.model_copy(update={"default_transit_days": None})}
    )
    envelope = compute_release_window(records(quote(transit=None)), policy)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.result["transit_source"] == "unknown"
    assert envelope.handoff is not None
    assert "transit time" in (envelope.handoff.question or "")


# --- other gaps ----------------------------------------------------------------------


def test_no_ros_date_asks_the_scheduler() -> None:
    envelope = compute_release_window(records(quote(), ros=None), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.SCHEDULER


def test_no_quote_asks_the_buyer() -> None:
    envelope = compute_release_window(records(), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.BUYER
    assert envelope.result["transit_source"] == "unknown"
    assert envelope.confidence == 0.2  # only the ROS date of five inputs is documented


def test_an_inverted_lead_time_range_is_not_used() -> None:
    envelope = compute_release_window(records(quote(lead=("44", "38"))), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN


def test_a_single_lead_time_gives_no_optimistic_date() -> None:
    envelope = compute_release_window(records(quote(lead=(None, "44"))), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.result["latest_release"] == "2026-12-16"
    assert envelope.result["optimistic_release"] is None
    assert envelope.result["lead_time_weeks"] == [44, 44]


def test_the_latest_of_two_disagreeing_quotes_governs() -> None:
    old = quote(doc_id="quote-old", lead=("40", "48"), quote_date=date(2026, 3, 1))
    envelope = compute_release_window(records(old, quote()), ALPHA_POLICY)
    assert envelope.result["latest_release"] == "2026-12-16"
    assert any("quote-old" in w for w in envelope.warnings)


def test_undated_disagreeing_quotes_need_a_person() -> None:
    first = quote(doc_id="quote-a", lead=("40", "48"), quote_date=None)
    second = quote(doc_id="quote-b", quote_date=None)
    envelope = compute_release_window(records(first, second), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.BUYER


def test_a_quote_dated_after_as_of_is_not_known_yet() -> None:
    future = quote(doc_id="quote-future", lead=("10", "12"), quote_date=date(2027, 1, 5))
    envelope = compute_release_window(records(quote(), future), ALPHA_POLICY)
    assert envelope.result["latest_release"] == "2026-12-16"


@pytest.mark.parametrize(
    ("until", "code"), [(date(2026, 9, 30), "quote_expired"), (None, "quote_unconfirmed")]
)
def test_unconfirmed_quote_makes_window_provisional(until: date | None, code: str) -> None:
    quoted = quote(validity=until)
    envelope = compute_release_window(records(quoted), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert "provisional" in envelope.summary.lower()
    assert envelope.result["latest_release"] == "2026-12-16"
    validity = next(f for f in envelope.findings if f.rule == "quote_validity")
    assert validity.status is RuleStatus.UNRESOLVED
    assert validity.code == code
    assert validity.evidence
    assert all(item.doc_id == quoted.doc_id for item in validity.evidence)
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.BUYER
    assert envelope.handoff.rule == validity.rule
    assert envelope.handoff.due_date == date(2026, 12, 7)


def test_a_verdict_for_another_package_is_refused() -> None:
    other = readiness(EnvelopeStatus.READY, package="UPS-1")
    with pytest.raises(WindowInputError, match="UPS-1"):
        compute_release_window(records(quote()), ALPHA_POLICY, readiness=other)


def test_dates_out_of_range_are_an_error_not_a_crash() -> None:
    envelope = compute_release_window(records(quote(), ros=date(1, 1, 20)), ALPHA_POLICY)
    assert envelope.status is EnvelopeStatus.ERROR
    assert envelope.result["latest_release"] is None


# --- citations -------------------------------------------------------------------------


def test_every_input_carries_its_source() -> None:
    envelope = compute_release_window(records(quote(transit=None)), ALPHA_POLICY)
    result = ReleaseWindowResult.model_validate(envelope.result)
    sources = {i.name: i.source.value for i in result.inputs}
    assert sources == {
        "assessment_input_hash": "readiness",
        "ros_date": "schedule",
        "site_buffer_days": "policy",
        "lead_time": "quote",
        "clock_basis": "quote",
        "week_type": "quote",
        "transit": "assumption",
        "total_float": "schedule",
        "cost_of_delay_per_day_usd": "policy",
    }
    assert all(i.evidence for i in result.inputs)
    for finding in envelope.findings:
        assert finding.status is not RuleStatus.FAIL
        if finding.status is RuleStatus.PASS:
            assert finding.evidence
    assumption = next(i for i in result.inputs if i.name == "transit").evidence[0]
    assert assumption.kind is EvidenceKind.ASSUMPTION
    assert assumption.source is not None
    assert assumption.source.startswith("policies/alpha.yaml:")
    assert assumption.source.endswith("window.default_transit_days")
    # Transit came from a default, so one of five document inputs is missing.
    assert envelope.confidence == 0.8


# --- what priority ranking reads -------------------------------------------------------


def test_the_window_carries_printed_float_and_the_policy_delay_cost() -> None:
    printed = ros_activity(date(2027, 11, 15), float_days=42)
    package = records(quote(), ros=None, activities=(printed,))
    envelope = compute_release_window(package, ALPHA_POLICY)
    result = ReleaseWindowResult.model_validate(envelope.result)
    link = result.schedule_activity
    assert link is not None
    assert (link.activity_code, link.total_float_days, link.float_source) == (
        "SWGR-A-ROS",
        42,
        "printed",
    )
    assert link.critical is False
    assert link.evidence[0].quote == "TF 42"
    assert result.cost_of_delay_per_day_usd == 120000
    cost = next(i for i in result.inputs if i.name == "cost_of_delay_per_day_usd")
    assert cost.source == "policy"
    assert (cost.evidence[0].source or "").endswith("priority.by_package_usd.SWGR-A")


def test_without_printed_float_the_critical_path_is_computed() -> None:
    other = ScheduleActivity(
        doc_id="schedule-xer",
        activity_code="OTHER",
        name=g("Long unrelated work", "schedule-xer", "OTHER"),
        duration_days=400,
    )
    manufacture = ScheduleActivity(
        doc_id="schedule-xer",
        activity_code="SWGR-A-MFG",
        name=g("SWGR-A: Manufacture", "schedule-xer", "SWGR-A-MFG"),
        package_tag=g("SWGR-A", "schedule-xer", "SWGR-A"),
        duration_days=200,
    )
    delivered = ros_activity(date(2027, 11, 15)).model_copy(
        update={"predecessors": [ActivityLink(predecessor="SWGR-A-MFG")]}
    )
    package = records(quote(), ros=None, activities=(other, manufacture, delivered))
    result = window(package, ALPHA_POLICY)
    link = result.schedule_activity
    assert link is not None
    assert link.float_source == "computed"
    cpm = critical_path(package.schedule_activities, SITE, date(2026, 12, 7))
    expected = min(a.computed_total_float_days for a in cpm.activities if a.package_tag)
    assert link.total_float_days == expected
    assert expected > 0
    assert link.critical is False
    assert result.latest_release == date(2026, 12, 16)
