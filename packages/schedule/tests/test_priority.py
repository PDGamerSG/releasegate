"""rank_release_priority: SPEC §7.2 sort keys over the synthetic Alpha portfolio.

The six Alpha packages are ranked from their readiness verdicts and computed windows
(as of Monday 7 December 2026). By SPEC §7.2 the order is GEN-1 (ready, window closed
6 days ago), SWGR-A and SWBD-1 (blocked, 9 and 15 days of slack), XFMR-2 (needs a
person), SWGR-B (partial release) and UPS-1 (ready, 30 days of slack).
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.enums import ClockBasis, EnvelopeStatus, Role, ToolName, WeekType
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.priority import PriorityResult
from releasegate_core.release_window import (
    InputSource,
    ReleaseWindowResult,
    ScheduleLink,
    TransitSource,
    WindowInput,
)
from releasegate_core.snapshot import snapshot_hash
from releasegate_schedule.priority import PriorityInputError, rank_release_priority
from releasegate_schedule.window import compute_release_window

from .conftest import ALPHA_POLICY, AS_OF, cite, quote, readiness, records


def computed_window(package: str, ros: date, lead: tuple[str, str], transit: int) -> Envelope:
    drawn = quote(doc_id=f"quote-{package.lower()}", lead=lead, transit=transit, package=package)
    return compute_release_window(records(drawn, ros=ros, package=package), ALPHA_POLICY)


def ready_pair(
    package: str, ros: date, lead: tuple[str, str], transit: int, *, partial: bool = False
) -> list[Envelope]:
    drawn = quote(doc_id=f"quote-{package.lower()}", lead=lead, transit=transit, package=package)
    snapshot = records(drawn, ros=ros, package=package)
    digest = snapshot_hash({"records": snapshot, "policy": ALPHA_POLICY})
    status = EnvelopeStatus.READY_PARTIAL if partial else EnvelopeStatus.READY
    verdict = readiness(status, package=package).model_copy(
        update={"result": {"input_hash": digest}}
    )
    return [verdict, compute_release_window(snapshot, ALPHA_POLICY)]


def alpha() -> list[Envelope]:
    xfmr_quote = quote(
        doc_id="quote-q-7731", lead=("30", "36"), basis=None, week_type=None, package="XFMR-2"
    )
    xfmr_window = compute_release_window(
        records(xfmr_quote, ros=date(2027, 9, 15), package="XFMR-2"), ALPHA_POLICY
    )
    return [
        readiness(EnvelopeStatus.BLOCKED, ("R5",), package="SWGR-A"),
        computed_window("SWGR-A", date(2027, 11, 15), ("38", "44"), 12),
        readiness(EnvelopeStatus.BLOCKED, ("R4",), package="SWBD-1"),
        computed_window("SWBD-1", date(2027, 11, 19), ("40", "44"), 10),
        readiness(
            EnvelopeStatus.NEEDS_HUMAN,
            unresolved=("R10",),
            package="XFMR-2",
            role=Role.SUPPLIER,
            due=date(2026, 12, 9),
        ),
        xfmr_window,
        *ready_pair("SWGR-B", date(2027, 11, 5), ("38", "44"), 8, partial=True),
        *ready_pair("GEN-1", date(2028, 1, 25), ("50", "56"), 14),
        *ready_pair("UPS-1", date(2027, 8, 11), ("24", "28"), 7),
    ]


def ranked(envelopes: list[Envelope]) -> PriorityResult:
    return PriorityResult.model_validate(rank_release_priority(envelopes).result)


def test_the_alpha_portfolio_in_spec_order() -> None:
    envelope = rank_release_priority(alpha())
    assert envelope.tool is ToolName.RANK_RELEASE_PRIORITY
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.project_id == "ALPHA"
    assert envelope.package_id is None
    result = PriorityResult.model_validate(envelope.result)
    assert [r.package_id for r in result.rows] == [
        "GEN-1",
        "SWGR-A",
        "SWBD-1",
        "XFMR-2",
        "SWGR-B",
        "UPS-1",
    ]
    assert [r.rank for r in result.rows] == [1, 2, 3, 4, 5, 6]
    assert [r.slack_days for r in result.rows] == [-6, 9, 15, None, 3, 30]
    assert result.as_of_date == date(2026, 12, 7)
    assert envelope.summary.startswith("6 packages ranked across ALPHA. First: ALPHA/GEN-1")


def test_each_row_says_what_to_do_who_does_it_and_by_when() -> None:
    rows = {r.package_id: r for r in ranked(alpha()).rows}
    swgr_a = rows["SWGR-A"]
    assert swgr_a.owner_role is Role.ENGINEER_OF_RECORD
    assert swgr_a.next_action == "Get an approved resubmittal from the engineer of record"
    assert swgr_a.due_date == date(2026, 12, 14)  # two site workdays before 16 Dec
    xfmr = rows["XFMR-2"]
    assert xfmr.owner_role is Role.BUYER  # the buyer asks the supplier
    assert xfmr.next_action.startswith("Ask the supplier for ")
    assert xfmr.due_date == date(2026, 12, 9)
    swgr_b = rows["SWGR-B"]
    assert swgr_b.next_action == "Release the authorized scope to manufacture"
    assert swgr_b.due_date == date(2026, 12, 8)
    gen = rows["GEN-1"]
    assert gen.owner_role is Role.BUYER
    assert "window closed 6 days ago" in gen.next_action
    assert gen.due_date == date(2026, 12, 7)
    ups = rows["UPS-1"]
    assert (ups.next_action, ups.due_date) == ("Release to manufacture", date(2027, 1, 4))


def test_rows_cite_their_evidence_and_sources() -> None:
    rows = {r.package_id: r for r in ranked(alpha()).rows}
    swgr_a = rows["SWGR-A"]
    quotes = {e.quote for e in swgr_a.evidence}
    assert "R5 evidence" in quotes  # the failing readiness finding
    assert "SWGR-A-ROS 2027-11-15" in quotes  # the ROS date of the window
    assert {s.tool for s in swgr_a.sources} == {
        ToolName.CHECK_RELEASE_READINESS,
        ToolName.COMPUTE_RELEASE_WINDOW,
    }
    assert "9 days of slack" in swgr_a.reason
    assert "delay costs USD 120,000 a day" in swgr_a.reason


def test_blocked_with_a_closed_window_comes_after_overdue_releases() -> None:
    late = [
        readiness(EnvelopeStatus.BLOCKED, ("R6",), package="SWGR-C"),
        computed_window("SWGR-C", date(2028, 1, 25), ("50", "56"), 14),
    ]
    result = ranked([*alpha(), *late])
    assert [r.package_id for r in result.rows[:3]] == ["GEN-1", "SWGR-C", "SWGR-A"]
    assert result.rows[1].severity == 0


def test_an_overdue_hand_off_is_due_today_and_says_how_late() -> None:
    overdue = readiness(EnvelopeStatus.BLOCKED, ("R4",), package="SWBD-1", due=date(2026, 12, 1))
    window = computed_window("SWBD-1", date(2027, 11, 19), ("40", "44"), 10)
    [row] = ranked([overdue, window]).rows
    assert (row.due_date, row.overdue_days) == (date(2026, 12, 7), 6)


def test_a_package_without_a_verdict_is_never_ranked_as_ready() -> None:
    lone = computed_window("UPS-2", date(2027, 8, 11), ("24", "28"), 7)
    envelope = rank_release_priority([*alpha(), lone])
    result = PriorityResult.model_validate(envelope.result)
    row = next(r for r in result.rows if r.package_id == "UPS-2")
    assert (row.status, row.severity) == ("unknown", 2)
    assert row.next_action == "Run the release readiness check"
    assert any("UPS-2: no readiness verdict" in w for w in envelope.warnings)


# --- tie breaks on hand-built windows -----------------------------------------------------


def window_envelope(
    package: str,
    slack: int | None,
    *,
    project: str = "ALPHA",
    total: int | None = None,
    critical: bool | None = None,
    cost: int | None = None,
) -> Envelope:
    link = (
        ScheduleLink(
            activity_code=f"{package}-ROS",
            total_float_days=total,
            float_source="printed" if total is not None else None,
            critical=critical,
            evidence=[cite("schedule", f"{package} TF {total}")],
        )
        if total is not None or critical is not None
        else None
    )
    result = ReleaseWindowResult(
        clock_basis=ClockBasis.FROM_RELEASE,
        week_type=WeekType.CALENDAR,
        lead_time_weeks=[38, 44],
        ros_date=date(2027, 11, 15),
        transit_days=12,
        transit_source=TransitSource.QUOTE,
        site_buffer_days=14,
        latest_release=None if slack is None else date(2026, 12, 7) + timedelta(days=slack),
        slack_days=slack,
        window_closed=None if slack is None else slack < 0,
        schedule_activity=link,
        cost_of_delay_per_day_usd=Decimal(cost) if cost is not None else None,
        as_of_date=date(2026, 12, 7),
        factory_calendar="factory",
        site_calendar="site",
        inputs=[
            WindowInput(
                name="assessment_input_hash",
                source=InputSource.READINESS,
                value=snapshot_hash([project, package]),
            )
        ],
    )
    return Envelope(
        tool=ToolName.COMPUTE_RELEASE_WINDOW,
        run_id=new_id(IdPrefix.RUN),
        as_of=AS_OF,
        project_id=project,
        package_id=package,
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=1.0,
        summary="Synthetic window.",
        result=result.model_dump(mode="json"),
    )


def ready(package: str, project: str = "ALPHA", *, partial: bool = False) -> Envelope:
    status = EnvelopeStatus.READY_PARTIAL if partial else EnvelopeStatus.READY
    return readiness(status, package=package, project=project).model_copy(
        update={"result": {"input_hash": snapshot_hash([project, package])}}
    )


def test_equal_slack_ranks_critical_then_lower_float_then_costlier() -> None:
    envelopes = [
        ready("P-1"),
        window_envelope("P-1", 10, total=20, cost=50_000),
        ready("P-2"),
        window_envelope("P-2", 10, total=5),
        ready("P-3"),
        window_envelope("P-3", 10, total=30, critical=True),
        ready("P-4"),
        window_envelope("P-4", 10, total=20, cost=90_000),
        ready("P-5"),
        window_envelope("P-5", 10),
    ]
    assert [r.package_id for r in ranked(envelopes).rows] == ["P-3", "P-2", "P-4", "P-1", "P-5"]


def test_unknown_slack_comes_before_known_slack() -> None:
    envelopes = [
        ready("P-1"),
        window_envelope("P-1", 0),
        ready("P-2"),
        window_envelope("P-2", None),
    ]
    assert [r.package_id for r in ranked(envelopes).rows] == ["P-2", "P-1"]


def test_overdue_ready_and_partial_releases_share_the_first_group() -> None:
    envelopes = [
        readiness(EnvelopeStatus.BLOCKED, ("R5",), package="P-1"),
        window_envelope("P-1", -30),
        ready("P-2"),
        window_envelope("P-2", -4),
        ready("P-3", partial=True),
        window_envelope("P-3", -10),
        ready("P-4"),
        window_envelope("P-4", -6),
        ready("P-5", partial=True),
        window_envelope("P-5", 0),
        ready("P-6"),
        window_envelope("P-6", None),
    ]
    assert [r.package_id for r in ranked(envelopes).rows] == [
        "P-3",
        "P-4",
        "P-2",
        "P-1",
        "P-5",
        "P-6",
    ]


def test_full_ties_break_on_project_then_package_id() -> None:
    envelopes = [
        ready("P-2"),
        window_envelope("P-2", 4),
        ready("P-1", "BETA"),
        window_envelope("P-1", 4, project="BETA"),
        ready("P-1"),
        window_envelope("P-1", 4),
    ]
    envelope = rank_release_priority(envelopes)
    rows = PriorityResult.model_validate(envelope.result).rows
    assert [(r.project_id, r.package_id) for r in rows] == [
        ("ALPHA", "P-1"),
        ("ALPHA", "P-2"),
        ("BETA", "P-1"),
    ]
    assert envelope.project_id is None  # a portfolio across projects


def test_the_portfolio_interleaves_projects_by_the_keys() -> None:
    envelopes = [
        *alpha(),
        readiness(EnvelopeStatus.BLOCKED, ("R3",), package="SWGR-1", project="BETA"),
        window_envelope("SWGR-1", 12, project="BETA"),
    ]
    result = ranked(envelopes)
    assert result.projects == ["ALPHA", "BETA"]
    order = [f"{r.project_id}/{r.package_id}" for r in result.rows]
    assert order[:4] == ["ALPHA/GEN-1", "ALPHA/SWGR-A", "BETA/SWGR-1", "ALPHA/SWBD-1"]


@settings(max_examples=40, deadline=None)
@given(st.permutations(list(range(12))))
def test_the_order_does_not_depend_on_input_order(permutation: list[int]) -> None:
    envelopes = alpha()
    shuffled = [envelopes[i] for i in permutation]
    assert [r.package_id for r in ranked(shuffled).rows] == [
        r.package_id for r in ranked(envelopes).rows
    ]


# --- refused input -------------------------------------------------------------------------


def test_only_readiness_and_window_envelopes_are_ranked() -> None:
    wrong = readiness(EnvelopeStatus.READY).model_copy(
        update={"tool": ToolName.MATCH_CONFIGURATION, "status": EnvelopeStatus.OK}
    )
    with pytest.raises(PriorityInputError, match="match_configuration"):
        rank_release_priority([wrong])


def test_two_verdicts_for_one_package_are_refused() -> None:
    with pytest.raises(PriorityInputError, match="Two check_release_readiness"):
        rank_release_priority([ready("P-1"), ready("P-1")])


def test_an_unscoped_envelope_is_refused() -> None:
    unscoped = ready("P-1").model_copy(update={"package_id": None})
    with pytest.raises(PriorityInputError, match="names no project and package"):
        rank_release_priority([unscoped])


def test_nothing_to_rank_is_refused() -> None:
    with pytest.raises(PriorityInputError):
        rank_release_priority([])
