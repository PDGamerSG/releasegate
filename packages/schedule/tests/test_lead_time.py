"""Lead-time ranges from past quotes (``estimate_lead_time``, RG-208).

Every record is synthetic. The quotes are built in memory, so each number of a range can
be traced to the quote that prints it.
"""

from __future__ import annotations

import hashlib
import random
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.enums import ClockBasis, ExtractionMethod, PackageType, Role, WeekType
from releasegate_core.evidence import Evidence
from releasegate_core.lead_time import (
    MIN_QUOTES_FOR_RANGE,
    LeadTimePosition,
    LeadTimeRange,
    LeadTimeRequest,
    LeadTimeResult,
    LeadTimeStatus,
    PackageRef,
)
from releasegate_core.records import Grounded, PackageRecords, Quote
from releasegate_schedule.lead_time import LeadTimeInputError, back_test, estimate_lead_time

from .conftest import AS_OF, quote

FIVE = [("30", "36"), ("34", "40"), ("38", "44"), ("40", "48"), ("44", "52")]


def package(
    number: int,
    lead: tuple[str | None, str | None] = ("38", "44"),
    *,
    project: str = "ALPHA",
    kind: PackageType = PackageType.SWITCHGEAR,
    basis: ClockBasis | None = ClockBasis.FROM_RELEASE,
    week_type: WeekType | None = WeekType.CALENDAR,
    quotes: list[Quote] | None = None,
    ambiguities: tuple[str, ...] = (),
    synthetic: bool = True,
) -> PackageRecords:
    tag = f"PKG-{number:02d}"
    own = quote(
        doc_id=f"quote-{project.lower()}-{number:02d}",
        number=f"Q-{number:02d}",
        lead=lead,
        basis=basis,
        week_type=week_type,
        package=tag,
        ambiguities=ambiguities,
    )
    return _read_from_text(
        PackageRecords(
            project_id=project,
            package_id=tag,
            package_type=kind,
            as_of=AS_OF,
            synthetic_data=synthetic,
            quotes=[own] if quotes is None else quotes,
        )
    )


def _read_from_text(records: PackageRecords) -> PackageRecords:
    """Mark every citation as read from a text layer, as ingestion does for a native PDF."""

    def mark(node: Any) -> None:
        if isinstance(node, dict):
            fields = cast(dict[str, Any], node)
            if "sha256" in fields and "quote" in fields:
                fields["method"] = ExtractionMethod.NATIVE_TEXT.value
            for value in fields.values():
                mark(value)
        elif isinstance(node, list):
            for value in cast(list[Any], node):
                mark(value)

    data = records.model_dump(mode="json")
    mark(data)
    return PackageRecords.model_validate(data)


def packages(leads: list[tuple[str, str]], *, synthetic: bool = True) -> list[PackageRecords]:
    return [
        package(number, lead, synthetic=synthetic) for number, lead in enumerate(leads, start=1)
    ]


def estimate(
    records: list[PackageRecords],
    *,
    target: PackageRef | None = None,
    package_type: PackageType | None = None,
) -> LeadTimeResult:
    return estimate_lead_time(
        LeadTimeRequest(records=records, as_of=AS_OF, target=target, package_type=package_type)
    )


def only_range(result: LeadTimeResult) -> LeadTimeRange:
    (found,) = result.ranges
    return found


def weeks(found: LeadTimeRange) -> list[str]:
    points = (
        found.shortest,
        found.typical_low,
        found.typical_high,
        found.plan_for,
        found.longest,
    )
    return [str(point.weeks) for point in points if point is not None]


# --- the range ---------------------------------------------------------------------------


def test_five_quotes_on_one_basis_give_a_range_of_printed_values() -> None:
    found = only_range(estimate(packages(FIVE)))
    assert found.status is LeadTimeStatus.OK
    assert (found.package_type, found.clock_basis, found.week_type) == (
        PackageType.SWITCHGEAR,
        ClockBasis.FROM_RELEASE,
        WeekType.CALENDAR,
    )
    assert found.sample_size == 5
    # Nearest rank: the third of five for the middle, the fifth of five for the 90th.
    assert weeks(found) == ["30", "38", "44", "52", "52"]
    assert found.handoff is None
    assert "typically 38 to 44 weeks, plan for 52" in found.summary


def test_every_point_cites_the_quote_that_prints_it() -> None:
    found = only_range(estimate(packages(FIVE)))
    assert found.typical_low is not None
    assert found.plan_for is not None
    assert (found.typical_low.project_id, found.typical_low.package_id) == ("ALPHA", "PKG-03")
    assert found.typical_low.evidence.doc_id == "quote-alpha-03"
    assert found.typical_low.evidence.quote == "38-44 weeks"
    assert found.plan_for.evidence.doc_id == "quote-alpha-05"
    assert found.plan_for.evidence.quote == "44-52 weeks"


def test_the_ninetieth_percentile_is_the_ninth_of_ten() -> None:
    leads = [(str(20 + n), str(30 + 2 * n)) for n in range(10)]
    found = only_range(estimate(packages(leads)))
    assert found.plan_for is not None
    assert found.longest is not None
    assert (found.plan_for.weeks, found.longest.weeks) == (Decimal("46"), Decimal("48"))


def test_each_package_is_listed_once_with_its_citations() -> None:
    found = only_range(estimate(packages(FIVE)))
    assert [q.package_id for q in found.quotes] == [f"PKG-0{n}" for n in range(1, 6)]
    first = found.quotes[0]
    assert (first.min_weeks, first.max_weeks) == (Decimal("30"), Decimal("36"))
    assert first.quote_number == "Q-01"
    assert first.quote_date == date(2026, 4, 10)
    assert {e.doc_id for e in first.evidence} == {"quote-alpha-01"}
    assert found.projects == ["ALPHA"]


def test_a_single_lead_time_counts_as_both_ends() -> None:
    records = [*packages(FIVE[:4]), package(5, (None, "50"))]
    found = only_range(estimate(records))
    assert (found.quotes[4].min_weeks, found.quotes[4].max_weeks) == (Decimal("50"), Decimal("50"))
    assert found.longest is not None
    assert found.longest.weeks == Decimal("50")


@pytest.mark.parametrize(
    ("kind", "word"),
    [(PackageType.UPS, "UPS"), (PackageType.ATS, "ATS"), (PackageType.PDU, "PDU")],
)
def test_an_abbreviated_equipment_type_is_printed_in_capitals(kind: PackageType, word: str) -> None:
    few = only_range(estimate([package(n, kind=kind) for n in range(1, 4)]))
    assert few.handoff is not None
    assert f"Only 3 {word} quotes" in few.handoff.reason
    assert f"for {word} equipment" in few.handoff.evidence_needed
    full = only_range(estimate([package(n, kind=kind) for n in range(1, 6)]))
    assert full.summary.startswith(f"5 {word} quotes")


def test_too_few_quotes_give_no_range_and_ask_a_person() -> None:
    found = only_range(estimate(packages(FIVE[:3])))
    assert found.status is LeadTimeStatus.NEEDS_HUMAN
    assert weeks(found) == []
    assert found.sample_size == 3
    assert len(found.quotes) == 3
    assert found.handoff is not None
    assert found.handoff.role is Role.PROCUREMENT_MANAGER
    assert "Only 3 switchgear quotes" in found.handoff.reason
    assert found.handoff.evidence_needed.startswith("2 more supplier quotes")
    assert "abstained" in found.confidence_basis


def test_quotes_on_different_bases_are_never_pooled() -> None:
    records = [
        *packages(FIVE),
        *[
            package(10 + n, lead, week_type=WeekType.WORKING)
            for n, lead in enumerate(FIVE[:2], start=1)
        ],
        package(20, ("10", "12"), basis=ClockBasis.ARO),
        package(30, ("60", "70"), kind=PackageType.TRANSFORMER),
    ]
    result = estimate(records)
    keys = [(r.package_type, r.clock_basis, r.week_type, r.sample_size) for r in result.ranges]
    assert keys == [
        (PackageType.SWITCHGEAR, ClockBasis.FROM_RELEASE, WeekType.CALENDAR, 5),
        (PackageType.SWITCHGEAR, ClockBasis.FROM_RELEASE, WeekType.WORKING, 2),
        (PackageType.SWITCHGEAR, ClockBasis.ARO, WeekType.CALENDAR, 1),
        (PackageType.TRANSFORMER, ClockBasis.FROM_RELEASE, WeekType.CALENDAR, 1),
    ]
    # The ten-week ARO quote did not pull the release-based range down.
    assert weeks(result.ranges[0]) == ["30", "38", "44", "52", "52"]


def test_one_type_can_be_asked_for() -> None:
    records = [*packages(FIVE), package(30, ("60", "70"), kind=PackageType.TRANSFORMER)]
    result = estimate(records, package_type=PackageType.TRANSFORMER)
    assert [r.package_type for r in result.ranges] == [PackageType.TRANSFORMER]


# --- quotes that are left out ------------------------------------------------------------


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        ({"basis": None}, "does not state what starts the lead-time clock"),
        ({"basis": ClockBasis.UNSTATED}, "does not state what starts the lead-time clock"),
        ({"week_type": None}, "calendar or working weeks"),
        ({"week_type": WeekType.UNSTATED}, "calendar or working weeks"),
        ({"lead": ("30", None)}, "states no longest lead time"),
        ({"lead": ("44", "38")}, "is longer than its longest"),
        ({"ambiguities": ("'8-10 weeks ARO/approval'",)}, "wording is ambiguous"),
        ({"kind": PackageType.OTHER}, "no equipment type"),
    ],
)
def test_a_quote_without_a_clear_basis_is_skipped_not_guessed(
    options: dict[str, Any], reason: str
) -> None:
    result = estimate([*packages(FIVE), package(9, **options)])
    assert only_range(result).sample_size == 5
    (skipped,) = result.skipped
    assert (skipped.project_id, skipped.package_id) == ("ALPHA", "PKG-09")
    assert reason in skipped.reason
    assert skipped.doc_id == "quote-alpha-09"
    assert skipped.evidence


def test_a_package_with_no_quote_is_skipped() -> None:
    result = estimate([*packages(FIVE), package(9, quotes=[])])
    (skipped,) = result.skipped
    assert skipped.doc_id is None
    assert "No supplier quote" in skipped.reason


def test_the_latest_of_several_quotes_counts_once() -> None:
    old = quote(doc_id="q-old", lead=("20", "24"), package="PKG-09", quote_date=date(2026, 1, 5))
    new = quote(doc_id="q-new", lead=("46", "50"), package="PKG-09", quote_date=date(2026, 6, 1))
    later = quote(doc_id="q-next", lead=("10", "12"), package="PKG-09", quote_date=date(2027, 2, 1))
    other = quote(doc_id="q-other", lead=("1", "2"), package="PKG-77")
    found = only_range(estimate([*packages(FIVE[:4]), package(9, quotes=[old, new, later, other])]))
    assert found.sample_size == 5
    assert found.quotes[4].doc_id == "q-new"
    assert found.quotes[4].max_weeks == Decimal("50")


def test_undated_quotes_that_disagree_are_skipped() -> None:
    one = quote(doc_id="q-one", lead=("20", "24"), package="PKG-09", quote_date=None)
    two = quote(doc_id="q-two", lead=("46", "50"), package="PKG-09", quote_date=None)
    result = estimate([*packages(FIVE), package(9, quotes=[one, two])])
    (skipped,) = result.skipped
    assert "2 quotes give different lead-time terms" in skipped.reason
    assert only_range(result).sample_size == 5


# --- confidence --------------------------------------------------------------------------


def test_confidence_is_the_coverage_of_the_sample() -> None:
    five = only_range(estimate(packages(FIVE)))
    ten = only_range(estimate(packages(FIVE + FIVE)))
    # (n - 1) / (n + 1), rounded down: 4/6 and 9/11.
    assert five.confidence == 0.66
    assert ten.confidence == 0.81
    assert five.confidence_basis == [
        "deterministic_order_statistics",
        "reading_floor:1.00",
        "method:native_text",
        "sample:5",
        "coverage:0.67",
    ]


def _reread(records: PackageRecords, method: ExtractionMethod, confidence: float) -> PackageRecords:
    (own,) = records.quotes
    high = own.lead_time_max_weeks
    assert high is not None
    evidence = Evidence(
        doc_id=high.evidence.doc_id,
        sha256=hashlib.sha256(b"scan").hexdigest(),
        page=1,
        quote=high.evidence.quote,
        method=method,
    )
    reread = Grounded[Decimal](value=high.value, evidence=evidence, confidence=confidence)
    return records.model_copy(
        update={"quotes": [own.model_copy(update={"lead_time_max_weeks": reread})]}
    )


def test_a_value_with_no_recorded_method_lowers_confidence() -> None:
    records = packages(FIVE + FIVE)
    (own,) = records[0].quotes
    high = own.lead_time_max_weeks
    assert high is not None
    unmarked = high.model_copy(
        update={"evidence": high.evidence.model_copy(update={"method": None})}
    )
    records[0] = records[0].model_copy(
        update={"quotes": [own.model_copy(update={"lead_time_max_weeks": unmarked})]}
    )
    found = only_range(estimate(records))
    # 0.95 for an unknown method x 9/11 coverage = 0.777..., rounded down.
    assert found.confidence == 0.77
    assert "method:unknown" in found.confidence_basis


def test_a_value_read_by_ocr_lowers_confidence() -> None:
    records = packages(FIVE + FIVE)
    records[0] = _reread(records[0], ExtractionMethod.OCR, 0.9)
    found = only_range(estimate(records))
    # 0.9 reading floor x 0.95 for OCR x 9/11 coverage = 0.6995..., rounded down.
    assert found.confidence == 0.69
    assert "reading_floor:0.90" in found.confidence_basis
    assert "method:ocr" in found.confidence_basis
    assert found.quotes[0].reading_confidence == 0.9


# --- one package's quote against the others ----------------------------------------------


def compare(
    lead: tuple[str | None, str | None],
    history: list[tuple[str, str]],
    *,
    basis: ClockBasis | None = ClockBasis.FROM_RELEASE,
    week_type: WeekType | None = WeekType.CALENDAR,
) -> LeadTimeResult:
    target = package(99, lead, basis=basis, week_type=week_type)
    result = estimate(
        [*packages(history), target],
        target=PackageRef(project_id="ALPHA", package_id="PKG-99"),
    )
    assert result.comparison is not None
    return result


def test_the_target_quote_is_compared_and_never_pooled() -> None:
    result = compare(("20", "24"), FIVE)
    found = only_range(result)
    assert found.sample_size == 5
    assert "PKG-99" not in [q.package_id for q in found.quotes]
    comparison = result.comparison
    assert comparison is not None
    assert comparison.quoted is not None
    assert comparison.quoted.max_weeks == Decimal("24")
    assert (comparison.past_quotes, comparison.past_quotes_longer) == (5, 5)


def test_a_quote_shorter_than_nine_in_ten_goes_to_the_buyer() -> None:
    comparison = compare(("20", "24"), FIVE).comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.SHORTER
    assert comparison.handoff is not None
    assert comparison.handoff.role is Role.BUYER
    assert "5 of 5 past switchgear quotes" in comparison.handoff.reason
    assert comparison.handoff.question is not None
    assert "20 to 24 weeks" in comparison.handoff.question
    assert "still uses this quote" in comparison.note


def test_a_quote_inside_the_history_needs_no_one() -> None:
    comparison = compare(("38", "45"), FIVE).comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.WITHIN
    assert comparison.past_quotes_longer == 2
    assert comparison.handoff is None


def test_a_quote_longer_than_every_past_quote_is_named() -> None:
    comparison = compare(("50", "60"), FIVE).comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.LONGER
    assert comparison.past_quotes_longer == 0
    assert comparison.handoff is None


def test_too_little_history_gives_no_comparison() -> None:
    comparison = compare(("20", "24"), FIVE[:4]).comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.NO_HISTORY
    assert comparison.past_quotes == 4
    assert comparison.handoff is None


def test_history_on_another_basis_does_not_count() -> None:
    comparison = compare(("20", "24"), FIVE, week_type=WeekType.WORKING).comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.NO_HISTORY
    assert comparison.past_quotes == 0


def test_a_target_without_a_usable_quote_is_reported() -> None:
    result = compare(("20", "24"), FIVE, basis=None)
    comparison = result.comparison
    assert comparison is not None
    assert comparison.position is LeadTimePosition.NO_HISTORY
    assert comparison.quoted is None
    assert "does not state what starts the lead-time clock" in comparison.note
    assert result.skipped == []


def test_the_target_is_compared_even_when_one_type_is_asked_for() -> None:
    target = package(99, ("20", "24"))
    result = estimate(
        [*packages(FIVE), target, package(30, ("60", "70"), kind=PackageType.TRANSFORMER)],
        target=PackageRef(project_id="ALPHA", package_id="PKG-99"),
        package_type=PackageType.SWITCHGEAR,
    )
    assert [r.package_type for r in result.ranges] == [PackageType.SWITCHGEAR]
    assert result.comparison is not None
    assert result.comparison.position is LeadTimePosition.SHORTER


# --- the request -------------------------------------------------------------------------


def test_a_package_given_twice_is_refused() -> None:
    with pytest.raises(LeadTimeInputError, match="given twice"):
        estimate([package(1), package(1)])


def test_a_target_that_was_not_sent_is_refused() -> None:
    with pytest.raises(LeadTimeInputError, match="not among the records"):
        estimate(packages(FIVE), target=PackageRef(project_id="ALPHA", package_id="PKG-99"))


def test_quotes_from_several_projects_are_pooled_and_named() -> None:
    records = [
        *packages(FIVE[:3]),
        *[package(n, lead, project="BETA") for n, lead in enumerate(FIVE[3:], start=1)],
    ]
    found = only_range(estimate(records))
    assert found.projects == ["ALPHA", "BETA"]
    assert found.sample_size == 5


def test_the_result_is_synthetic_when_any_record_is() -> None:
    assert estimate(packages(FIVE)).synthetic_data is True
    assert estimate(packages(FIVE, synthetic=False)).synthetic_data is False
    mixed = [*packages(FIVE[:4], synthetic=False), package(5)]
    assert estimate(mixed).synthetic_data is True


def test_the_method_is_stated() -> None:
    result = estimate(packages(FIVE))
    assert "nearest rank" in result.method
    assert result.as_of == datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


# --- back-test ---------------------------------------------------------------------------


def _two_projects(
    alpha: list[tuple[str, str]], beta: list[tuple[str, str]]
) -> list[PackageRecords]:
    return [
        *packages(alpha),
        *[package(n, lead, project="BETA") for n, lead in enumerate(beta, start=1)],
    ]


def test_the_back_test_checks_each_project_against_the_others() -> None:
    alpha = [("30", "36"), ("32", "38"), ("34", "40"), ("36", "42"), ("38", "44")]
    beta = [("31", "37"), ("33", "39"), ("35", "41"), ("37", "43"), ("20", "60")]
    report = back_test(LeadTimeRequest(records=_two_projects(alpha, beta), as_of=AS_OF))
    (group,) = report.groups
    # Each project's five quotes are checked against the other project's five.
    assert (group.quotes, group.not_tested) == (10, 0)
    # Alpha's 30-36 is shorter than Beta's shortest but one, yet Beta's 20-60 covers all
    # of Alpha. Beta's 20-60 is outside Alpha's 30 to 44, and the other four are inside.
    assert group.inside == 9
    # Beta's plan_for is 60, so all of Alpha is within it. Alpha's is 44: only 20-60 is over.
    assert group.within_plan == 9
    # Five others each time: (5 - 1) / (5 + 1), rounded down.
    assert group.expected_inside_floor == 0.66
    assert (report.quotes, report.inside, report.within_plan) == (10, 9, 9)
    assert report.synthetic_data is True


def test_the_back_test_does_not_test_against_too_little_history() -> None:
    alpha = [("30", "36"), ("32", "38"), ("34", "40"), ("36", "42"), ("38", "44")]
    report = back_test(LeadTimeRequest(records=_two_projects(alpha, [("31", "37")]), as_of=AS_OF))
    (group,) = report.groups
    # Beta's one quote is checked against Alpha's five. Alpha's five have only one other.
    assert (group.quotes, group.not_tested) == (1, 5)
    assert (group.inside, group.within_plan) == (1, 1)


def test_one_project_alone_gives_nothing_to_test() -> None:
    report = back_test(LeadTimeRequest(records=packages(FIVE + FIVE), as_of=AS_OF))
    assert report.groups == []
    assert (report.quotes, report.not_tested) == (0, 0)


# --- properties --------------------------------------------------------------------------

_lead = st.tuples(st.integers(1, 200), st.integers(0, 60)).map(
    lambda pair: (str(pair[0]), str(pair[0] + pair[1]))
)


@settings(max_examples=200, deadline=None)
@given(leads=st.lists(_lead, min_size=MIN_QUOTES_FOR_RANGE, max_size=40), seed=st.integers())
def test_a_range_is_ordered_printed_and_independent_of_input_order(
    leads: list[tuple[str, str]], seed: int
) -> None:
    records = packages(leads)
    found = only_range(estimate(records))
    points = [Decimal(w) for w in weeks(found)]
    assert len(points) == 5
    assert points == sorted(points)
    printed = {Decimal(value) for lead in leads for value in lead}
    assert set(points) <= printed
    assert points[0] == min(Decimal(low) for low, _ in leads)
    assert points[4] == max(Decimal(high) for _, high in leads)
    shuffled = list(records)
    random.Random(seed).shuffle(shuffled)
    assert only_range(estimate(shuffled)) == found


@settings(max_examples=100, deadline=None)
@given(leads=st.lists(_lead, min_size=1, max_size=40))
def test_confidence_never_falls_when_a_quote_is_added(leads: list[tuple[str, str]]) -> None:
    before = only_range(estimate(packages(leads))).confidence
    after = only_range(estimate(packages([*leads, ("40", "48")]))).confidence
    assert 0 <= before <= after < 1
