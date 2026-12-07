"""Lead-time ranges from past supplier quotes (``estimate_lead_time``, RG-208).

The specialist answers "how long do suppliers quote for this kind of equipment?" from
the quotes on file, and shows whether one package's own quote is short against them.
Everything here is deterministic code over records ``ingest_documents`` returned. No
model is called.

How a range is built:

1. One quote counts per package: its only quote, or the latest when several differ
   (as the release window chooses). Quotes dated after ``as_of`` are not known yet.
2. A quote is pooled only with quotes that count the same thing: the same equipment
   type, the same event that starts the clock, and the same kind of week. A quote that
   does not state its basis, or states it ambiguously, is listed in ``skipped``.
3. Every point of a range is a value one of those quotes prints, chosen by nearest rank,
   so each number has a citation. Nothing is averaged or interpolated.
4. Fewer than :data:`~releasegate_core.lead_time.MIN_QUOTES_FOR_RANGE` quotes on a basis
   give no range. The quotes are listed and a person is asked for more.

Confidence comes from the evidence, never from a model. It is the product of the lowest
reading confidence of the values used, the factor of the least certain extraction
method, and the coverage of the sample: for ``n`` past quotes, the chance that one more
quote from the same population falls between the shortest and the longest of them is at
least ``(n - 1) / (n + 1)``, whatever the distribution. It is rounded down to two
decimals. :func:`back_test` measures that coverage on projects the range has not seen.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from releasegate_core.enums import ClockBasis, ExtractionMethod, PackageType, Role, WeekType
from releasegate_core.evidence import Evidence, Handoff
from releasegate_core.lead_time import (
    MIN_QUOTES_FOR_RANGE,
    LeadTimeComparison,
    LeadTimePoint,
    LeadTimePosition,
    LeadTimeRange,
    LeadTimeRequest,
    LeadTimeResult,
    LeadTimeStatus,
    QuotedLeadTime,
    SkippedQuote,
)
from releasegate_core.records import Grounded, PackageRecords, Quote

METHOD: Final = (
    "One quote counts per package: its only quote, or the latest when several differ. "
    "Quotes are pooled only when they share the equipment type, the event that starts the "
    "lead-time clock and the kind of week. Each point is a value one of those quotes "
    "prints, chosen by nearest rank: typical_low and typical_high are the middle quote's "
    "shortest and longest lead times, and plan_for is the longest lead time at the 90th "
    f"percentile. Fewer than {MIN_QUOTES_FOR_RANGE} quotes on a basis give no range. "
    "Confidence is the lowest reading confidence, times the extraction-method factor, "
    "times (n - 1) / (n + 1), the distribution-free lower bound on the chance that one "
    "more quote falls between the shortest and the longest."
)

METHOD_FACTOR: Final[dict[ExtractionMethod, float]] = {
    ExtractionMethod.NATIVE_TEXT: 1.0,
    ExtractionMethod.SPREADSHEET: 1.0,
    ExtractionMethod.SCHEDULE: 1.0,
    ExtractionMethod.EMAIL: 1.0,
    ExtractionMethod.STRUCTURED_INPUT: 1.0,
    ExtractionMethod.OCR: 0.95,
    ExtractionMethod.VISION: 0.95,
    ExtractionMethod.MODEL_EXTRACTED: 0.9,
    ExtractionMethod.MANUAL: 0.9,
}
"""The factors of ``releasegate_rules.confidence``; a repository test keeps them equal."""
UNKNOWN_METHOD_FACTOR: Final = 0.95

SHORT_QUOTE_SHARE: Final = Decimal("0.9")
"""A quote is short against history when at least this share of past quotes is longer."""

_BASIS_WORDS: Final[dict[ClockBasis, str]] = {
    ClockBasis.ARO: "after receipt of order",
    ClockBasis.FROM_DRAWING_APPROVAL: "from drawing approval",
    ClockBasis.FROM_RELEASE: "from release to manufacture",
}

type _Group = tuple[PackageType, ClockBasis, WeekType]


class LeadTimeInputError(ValueError):
    """The request cannot be answered as given."""


@dataclass(frozen=True)
class _Sample:
    group: _Group
    quoted: QuotedLeadTime
    low_evidence: Evidence
    high_evidence: Evidence
    method_factor: float
    method_code: str


def estimate_lead_time(request: LeadTimeRequest) -> LeadTimeResult:
    """Lead-time ranges by equipment type and basis, from the quotes in ``request``."""
    today = request.as_of.date()
    seen: set[tuple[str, str]] = set()
    for records in request.records:
        key = (records.project_id, records.package_id)
        if key in seen:
            raise LeadTimeInputError(
                f"package {records.project_id}/{records.package_id} is given twice"
            )
        seen.add(key)
    target = (request.target.project_id, request.target.package_id) if request.target else None
    if target is not None and target not in seen:
        raise LeadTimeInputError(
            f"the target package {target[0]}/{target[1]} is not among the records"
        )

    samples: list[_Sample] = []
    skipped: list[SkippedQuote] = []
    target_sample: _Sample | None = None
    target_skip: SkippedQuote | None = None
    target_records: PackageRecords | None = None
    for records in request.records:
        is_target = (records.project_id, records.package_id) == target
        if is_target:
            target_records = records
        elif request.package_type is not None and records.package_type is not request.package_type:
            continue
        outcome = _sample(records, today)
        if is_target:
            # The quote under check is compared with the others, never pooled with them.
            if isinstance(outcome, _Sample):
                target_sample = outcome
            else:
                target_skip = outcome
        elif isinstance(outcome, _Sample):
            samples.append(outcome)
        else:
            skipped.append(outcome)

    groups: dict[_Group, list[_Sample]] = defaultdict(list)
    for sample in samples:
        groups[sample.group].append(sample)
    ranges = [_range(group, members) for group, members in groups.items()]
    ranges.sort(
        key=lambda r: (-r.sample_size, r.package_type.value, r.clock_basis.value, r.week_type.value)
    )
    comparison = None
    if target_records is not None:
        comparison = _compare(target_records, target_sample, target_skip, groups)
    return LeadTimeResult(
        as_of=request.as_of,
        method=METHOD,
        ranges=ranges,
        skipped=sorted(skipped, key=lambda s: (s.project_id, s.package_id)),
        comparison=comparison,
        synthetic_data=any(records.synthetic_data for records in request.records),
    )


# --- one package's quote ----------------------------------------------------------------


def _tag(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _terms(quote: Quote) -> tuple[object, ...]:
    def value(grounded: Grounded[Any] | None) -> object:
        return grounded.value if grounded is not None else None

    return (
        value(quote.lead_time_min_weeks),
        value(quote.lead_time_max_weeks),
        value(quote.clock_basis),
        value(quote.week_type),
        tuple(quote.ambiguities),
    )


def _quote_evidence(quote: Quote) -> list[Evidence]:
    fields: tuple[Grounded[Any] | None, ...] = (
        quote.lead_time_max_weeks,
        quote.lead_time_min_weeks,
        quote.clock_basis,
        quote.week_type,
        quote.quote_number,
    )
    return _unique(f.evidence for f in fields if f is not None)


def _unique(evidence: Iterable[Evidence]) -> list[Evidence]:
    kept: list[Evidence] = []
    for item in evidence:
        if item not in kept:
            kept.append(item)
    return kept


def _governing(records: PackageRecords, today: date) -> Quote | str:
    """The package's quote, or why none can be chosen."""
    package = _tag(records.package_id)
    mine = [
        q
        for q in records.quotes
        if (q.package_tag is None or _tag(q.package_tag.value) == package)
        and (q.quote_date is None or q.quote_date.value <= today)
    ]
    if not mine:
        return "No supplier quote for the package is on file"
    if len({_terms(q) for q in mine}) == 1:
        return max(mine, key=lambda q: (q.quote_date.value if q.quote_date else date.min, q.doc_id))
    dates = [q.quote_date.value for q in mine if q.quote_date is not None]
    if len(dates) == len(mine):
        newest = [q for q in mine if q.quote_date is not None and q.quote_date.value == max(dates)]
        if len(newest) == 1:
            return newest[0]
    return (
        f"{len(mine)} quotes give different lead-time terms, and their dates do not show "
        "which is the latest"
    )


def _sample(records: PackageRecords, today: date) -> _Sample | SkippedQuote:
    def skip(reason: str, quote: Quote | None = None) -> SkippedQuote:
        return SkippedQuote(
            project_id=records.project_id,
            package_id=records.package_id,
            doc_id=quote.doc_id if quote is not None else None,
            reason=reason,
            evidence=_quote_evidence(quote) if quote is not None else [],
        )

    chosen = _governing(records, today)
    if isinstance(chosen, str):
        return skip(chosen)
    quote = chosen
    if records.package_type is PackageType.OTHER:
        return skip("The package has no equipment type, so its quote is not comparable", quote)
    high, low = quote.lead_time_max_weeks, quote.lead_time_min_weeks
    if high is None:
        return skip("The quote states no longest lead time", quote)
    if low is not None and low.value > high.value:
        return skip(
            f"The quote's shortest lead time, {_text(low.value)} weeks, is longer than its "
            f"longest, {_text(high.value)} weeks",
            quote,
        )
    if quote.ambiguities:
        return skip(
            "The quote's lead-time wording is ambiguous: " + "; ".join(quote.ambiguities), quote
        )
    basis, weeks = quote.clock_basis, quote.week_type
    if basis is None or basis.value is ClockBasis.UNSTATED:
        return skip("The quote does not state what starts the lead-time clock", quote)
    if weeks is None or weeks.value is WeekType.UNSTATED:
        return skip(
            "The quote does not say whether the lead time is in calendar or working weeks", quote
        )
    used: list[Grounded[Any]] = [high, basis, weeks]
    if low is not None:
        used.append(low)
    factor, code = _method(g.evidence for g in used)
    return _Sample(
        group=(records.package_type, basis.value, weeks.value),
        quoted=QuotedLeadTime(
            project_id=records.project_id,
            package_id=records.package_id,
            doc_id=quote.doc_id,
            supplier_name=quote.supplier_name.value if quote.supplier_name else None,
            quote_number=quote.quote_number.value if quote.quote_number else None,
            quote_date=quote.quote_date.value if quote.quote_date else None,
            min_weeks=low.value if low is not None else high.value,
            max_weeks=high.value,
            reading_confidence=min(g.confidence for g in used),
            evidence=_quote_evidence(quote),
        ),
        low_evidence=low.evidence if low is not None else high.evidence,
        high_evidence=high.evidence,
        method_factor=factor,
        method_code=code,
    )


def _method(evidence: Iterable[Evidence]) -> tuple[float, str]:
    """The factor and name of the least certain way a used value was read."""
    worst: tuple[float, str] = (1.0, ExtractionMethod.NATIVE_TEXT.value)
    for item in evidence:
        if item.method is None:
            candidate = (UNKNOWN_METHOD_FACTOR, "unknown")
        else:
            candidate = (METHOD_FACTOR[item.method], item.method.value)
        if candidate[0] < worst[0]:
            worst = candidate
    return worst


# --- one range --------------------------------------------------------------------------


def _text(weeks: Decimal) -> str:
    return format(weeks.normalize(), "f")


def _nearest_rank(count: int, percent: int) -> int:
    """Zero-based index of the nearest-rank percentile in ``count`` sorted values."""
    return max(1, math.ceil(percent * count / 100)) - 1


def _point(
    samples: Sequence[_Sample],
    weeks: Callable[[_Sample], Decimal],
    evidence: Callable[[_Sample], Evidence],
    percent: int,
) -> LeadTimePoint:
    ordered = sorted(samples, key=lambda s: (weeks(s), s.quoted.project_id, s.quoted.package_id))
    chosen = ordered[_nearest_rank(len(ordered), percent)]
    return LeadTimePoint(
        weeks=weeks(chosen),
        project_id=chosen.quoted.project_id,
        package_id=chosen.quoted.package_id,
        evidence=evidence(chosen),
    )


def _floor2(value: float) -> float:
    return math.floor(value * 100 + 1e-9) / 100


def _confidence(samples: Sequence[_Sample]) -> tuple[float, list[str]]:
    count = len(samples)
    reading = min(s.quoted.reading_confidence for s in samples)
    factor, code = min(((s.method_factor, s.method_code) for s in samples), key=lambda m: m[0])
    coverage = (count - 1) / (count + 1)
    basis = [
        "deterministic_order_statistics",
        f"reading_floor:{reading:.2f}",
        f"method:{code}",
        f"sample:{count}",
        f"coverage:{coverage:.2f}",
    ]
    if count < MIN_QUOTES_FOR_RANGE:
        basis.append("abstained")
    return _floor2(reading * factor * coverage), basis


def _basis_phrase(group: _Group) -> str:
    _, basis, weeks = group
    return f"in {weeks.value} weeks {_BASIS_WORDS[basis]}"


_ABBREVIATED = {PackageType.UPS: "UPS", PackageType.ATS: "ATS", PackageType.PDU: "PDU"}


def _type_word(package_type: PackageType) -> str:
    """The equipment type as a sentence prints it: abbreviations in capitals."""
    return _ABBREVIATED.get(package_type, package_type.value)


def _noun(group: _Group, count: int) -> str:
    return f"{_type_word(group[0])} quote" + ("" if count == 1 else "s")


def _range(group: _Group, samples: Sequence[_Sample]) -> LeadTimeRange:
    package_type, basis, weeks = group
    ordered = sorted(samples, key=lambda s: (s.quoted.project_id, s.quoted.package_id))
    count = len(ordered)
    suppliers = {s.quoted.supplier_name.casefold() for s in ordered if s.quoted.supplier_name}
    projects = sorted({s.quoted.project_id for s in ordered})
    confidence, confidence_basis = _confidence(ordered)
    counted = f"{count} {_noun(group, count)} {_basis_phrase(group)}"

    def low(sample: _Sample) -> Decimal:
        return sample.quoted.min_weeks

    def high(sample: _Sample) -> Decimal:
        return sample.quoted.max_weeks

    def low_evidence(sample: _Sample) -> Evidence:
        return sample.low_evidence

    def high_evidence(sample: _Sample) -> Evidence:
        return sample.high_evidence

    if count < MIN_QUOTES_FOR_RANGE:
        missing = MIN_QUOTES_FOR_RANGE - count
        return LeadTimeRange(
            package_type=package_type,
            clock_basis=basis,
            week_type=weeks,
            status=LeadTimeStatus.NEEDS_HUMAN,
            sample_size=count,
            suppliers=len(suppliers),
            projects=projects,
            confidence=confidence,
            confidence_basis=confidence_basis,
            summary=f"No range: only {counted}, and a range needs at least "
            f"{MIN_QUOTES_FOR_RANGE}. The quotes on file are listed.",
            handoff=Handoff(
                role=Role.PROCUREMENT_MANAGER,
                reason=f"Only {counted}; a range needs at least {MIN_QUOTES_FOR_RANGE}",
                evidence_needed=f"{missing} more supplier quote{'' if missing == 1 else 's'} "
                f"for {_type_word(package_type)} equipment that state the lead time "
                f"{_basis_phrase(group)}",
                rule="lead_time_range",
            ),
            quotes=[s.quoted for s in ordered],
        )
    shortest = _point(ordered, low, low_evidence, 0)
    typical_low = _point(ordered, low, low_evidence, 50)
    typical_high = _point(ordered, high, high_evidence, 50)
    plan_for = _point(ordered, high, high_evidence, 90)
    longest = _point(ordered, high, high_evidence, 100)
    return LeadTimeRange(
        package_type=package_type,
        clock_basis=basis,
        week_type=weeks,
        status=LeadTimeStatus.OK,
        sample_size=count,
        suppliers=len(suppliers),
        projects=projects,
        shortest=shortest,
        typical_low=typical_low,
        typical_high=typical_high,
        plan_for=plan_for,
        longest=longest,
        confidence=confidence,
        confidence_basis=confidence_basis,
        summary=f"{counted}: typically {_text(typical_low.weeks)} to "
        f"{_text(typical_high.weeks)} weeks, plan for {_text(plan_for.weeks)}. The shortest "
        f"offer is {_text(shortest.weeks)} weeks and the longest is {_text(longest.weeks)}.",
        quotes=[s.quoted for s in ordered],
    )


# --- back-test ---------------------------------------------------------------------------


class BackTestGroup(BaseModel):
    """Held-out results for the quotes of one equipment type on one basis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    package_type: PackageType
    clock_basis: ClockBasis
    week_type: WeekType
    quotes: int
    """Quotes checked against a range built from the other projects' quotes."""
    inside: int
    """Of those, the quotes whose whole range fell between the others' shortest and longest."""
    within_plan: int
    """Of those, the quotes whose longest lead time was at most the others' ``plan_for``."""
    expected_inside_floor: float
    """The mean, over the quotes checked, of the lower bound the confidence uses:
    (n - 1) / (n + 1) for the ``n`` quotes of the other projects."""
    not_tested: int
    """Quotes left unchecked because the other projects held too few quotes for a range."""


class BackTest(BaseModel):
    """How often a range built from other projects held for a project it had not seen."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    groups: list[BackTestGroup]
    quotes: int
    inside: int
    within_plan: int
    not_tested: int
    synthetic_data: bool


def back_test(request: LeadTimeRequest) -> BackTest:
    """Hold each project out in turn and check its quotes against the other projects.

    For each project and each basis, the range is built from the quotes of every other
    project, and each quote of the held-out project is checked against it. Leaving out
    one quote at a time would prove nothing: by construction all but the two extreme
    quotes of a sample fall inside the rest. Holding out a project asks the real
    question, whether the quotes of one project predict another's.

    A quote is not tested when the other projects hold fewer than
    :data:`MIN_QUOTES_FOR_RANGE` quotes on its basis. ``request.target`` is ignored.
    """
    today = request.as_of.date()
    groups: dict[_Group, list[_Sample]] = defaultdict(list)
    for records in request.records:
        if request.package_type is not None and records.package_type is not request.package_type:
            continue
        outcome = _sample(records, today)
        if isinstance(outcome, _Sample):
            groups[outcome.group].append(outcome)
    tested: list[BackTestGroup] = []
    for group, members in groups.items():
        checked = inside = within_plan = not_tested = 0
        floors = 0.0
        for held_out in members:
            others = [m for m in members if m.quoted.project_id != held_out.quoted.project_id]
            if len(others) < MIN_QUOTES_FOR_RANGE:
                not_tested += 1
                continue
            checked += 1
            floors += (len(others) - 1) / (len(others) + 1)
            lows = [m.quoted.min_weeks for m in others]
            highs = sorted(m.quoted.max_weeks for m in others)
            if min(lows) <= held_out.quoted.min_weeks and held_out.quoted.max_weeks <= highs[-1]:
                inside += 1
            if held_out.quoted.max_weeks <= highs[_nearest_rank(len(highs), 90)]:
                within_plan += 1
        if checked == 0:
            continue
        tested.append(
            BackTestGroup(
                package_type=group[0],
                clock_basis=group[1],
                week_type=group[2],
                quotes=checked,
                inside=inside,
                within_plan=within_plan,
                expected_inside_floor=_floor2(floors / checked),
                not_tested=not_tested,
            )
        )
    tested.sort(
        key=lambda g: (-g.quotes, g.package_type.value, g.clock_basis.value, g.week_type.value)
    )
    return BackTest(
        groups=tested,
        quotes=sum(g.quotes for g in tested),
        inside=sum(g.inside for g in tested),
        within_plan=sum(g.within_plan for g in tested),
        not_tested=sum(g.not_tested for g in tested),
        synthetic_data=any(records.synthetic_data for records in request.records),
    )


# --- one package's quote against the others ----------------------------------------------


def _compare(
    records: PackageRecords,
    sample: _Sample | None,
    skip: SkippedQuote | None,
    groups: dict[_Group, list[_Sample]],
) -> LeadTimeComparison:
    if sample is None:
        reason = skip.reason if skip is not None else "No supplier quote is on file"
        reason = reason.rstrip(".")
        return LeadTimeComparison(
            project_id=records.project_id,
            package_id=records.package_id,
            position=LeadTimePosition.NO_HISTORY,
            package_type=records.package_type,
            past_quotes=0,
            past_quotes_longer=0,
            note=f"The package's own quote cannot be compared: {reason}.",
        )
    package_type, basis, weeks = sample.group
    past = groups.get(sample.group, [])
    quoted = sample.quoted
    longer = sum(1 for other in past if other.quoted.max_weeks > quoted.max_weeks)
    shown = (
        f"{_text(quoted.min_weeks)} to {_text(quoted.max_weeks)}"
        if quoted.min_weeks != quoted.max_weeks
        else _text(quoted.max_weeks)
    )
    counted = f"{len(past)} past {_noun(sample.group, len(past))} {_basis_phrase(sample.group)}"
    state = "states" if longer == 1 else "state"

    def comparison(
        position: LeadTimePosition, note: str, handoff: Handoff | None = None
    ) -> LeadTimeComparison:
        return LeadTimeComparison(
            project_id=records.project_id,
            package_id=records.package_id,
            position=position,
            quoted=quoted,
            package_type=package_type,
            clock_basis=basis,
            week_type=weeks,
            past_quotes=len(past),
            past_quotes_longer=longer,
            note=note,
            handoff=handoff,
        )

    if len(past) < MIN_QUOTES_FOR_RANGE:
        return comparison(
            LeadTimePosition.NO_HISTORY,
            f"The quote states {shown} weeks. Only {counted} are on file, and a comparison "
            f"needs at least {MIN_QUOTES_FOR_RANGE}.",
        )
    if longer >= SHORT_QUOTE_SHARE * len(past):
        reason = (
            f"The quote for {records.package_id} states {shown} weeks, and {longer} of "
            f"{counted} {state} a longer lead time"
        )
        return comparison(
            LeadTimePosition.SHORTER,
            f"{reason}. The release window still uses this quote; confirm it before the "
            "schedule relies on it.",
            Handoff(
                role=Role.BUYER,
                reason=reason,
                evidence_needed="The supplier's written confirmation of the lead time and of "
                "what makes it achievable, such as a reserved production slot",
                question=f"Please confirm the lead time of {shown} weeks for "
                f"{records.package_id} and what makes it achievable.",
                rule="lead_time_range",
            ),
        )
    if all(other.quoted.max_weeks < quoted.max_weeks for other in past):
        return comparison(
            LeadTimePosition.LONGER,
            f"The quote states {shown} weeks, longer than each of {counted}. Check the "
            "release window against the required-on-site date.",
        )
    return comparison(
        LeadTimePosition.WITHIN,
        f"The quote states {shown} weeks, and {longer} of {counted} {state} a longer lead time.",
    )


__all__ = [
    "METHOD",
    "METHOD_FACTOR",
    "SHORT_QUOTE_SHARE",
    "UNKNOWN_METHOD_FACTOR",
    "BackTest",
    "BackTestGroup",
    "LeadTimeInputError",
    "back_test",
    "estimate_lead_time",
]
