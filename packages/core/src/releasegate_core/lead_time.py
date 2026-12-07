"""Lead-time ranges from past supplier quotes: the request and result of
``estimate_lead_time`` (RG-208).

A range answers "how long do suppliers quote for this kind of equipment?" from the
quotes already on file, before a package has a quote of its own, and shows whether a new
quote is short against that history. Every number in a range is a value a cited quote
prints. Nothing is averaged, interpolated or predicted by a model.

Quotes are pooled only when they count the same thing: the same equipment type, the same
event that starts the clock, and the same kind of week. A quote that does not state its
basis is listed in ``skipped`` with the reason, never pooled under a guess.

Like the release calendar (ADR 0009), the result is a read-only view over records the
specialists already returned. It is not a ``releasegate/1.0`` envelope, and ``ToolName``
stays closed. Each range still carries what the brief asks of a specialist: citations, a
confidence computed from the evidence with its basis, and a hand-off when a person must
act.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import ClockBasis, PackageType, WeekType
from releasegate_core.evidence import Evidence, Handoff
from releasegate_core.records import PackageRecords

MAX_LEAD_TIME_RECORDS = 200
"""Packages one request accepts."""

MIN_QUOTES_FOR_RANGE = 5
"""Quotes on one basis below which no range is given and a person is asked instead."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LeadTimeStatus(StrEnum):
    OK = "ok"
    """Enough quotes on one basis: the range is given."""
    NEEDS_HUMAN = "needs_human"
    """Too few quotes on one basis: the quotes are listed, no range is given."""


class LeadTimePosition(StrEnum):
    """Where a package's own quote sits against the past quotes on its basis."""

    SHORTER = "shorter_than_history"
    """At least nine in ten past quotes state a longer longest lead time."""
    WITHIN = "within_history"
    LONGER = "longer_than_history"
    """Its longest lead time is longer than every past quote's."""
    NO_HISTORY = "no_history"
    """Too few past quotes on its basis to compare."""


class PackageRef(_Frozen):
    project_id: Annotated[str, Field(min_length=1)]
    package_id: Annotated[str, Field(min_length=1)]


class QuotedLeadTime(_Frozen):
    """One past quote a range rests on, with the lines that print its lead time."""

    project_id: str
    package_id: str
    doc_id: str
    supplier_name: str | None = None
    quote_number: str | None = None
    quote_date: dt.date | None = None
    min_weeks: Decimal
    max_weeks: Decimal
    """Equal to ``min_weeks`` when the quote gives one lead time and no range."""
    reading_confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    """The lowest reading confidence of the values used: 1.0 for a text layer, the OCR
    confidence otherwise. Never a model's opinion of itself."""
    evidence: Annotated[list[Evidence], Field(min_length=1)]

    @model_validator(mode="after")
    def _range_is_ordered(self) -> Self:
        if self.min_weeks > self.max_weeks:
            raise ValueError("min_weeks must not exceed max_weeks")
        return self


class LeadTimePoint(_Frozen):
    """One number of a range: a value a past quote prints, and where it prints it."""

    weeks: Decimal
    project_id: str
    package_id: str
    evidence: Evidence


class LeadTimeRange(_Frozen):
    """What suppliers quoted for one equipment type on one basis."""

    package_type: PackageType
    clock_basis: ClockBasis
    week_type: WeekType
    status: LeadTimeStatus
    sample_size: Annotated[int, Field(ge=1)]
    """Packages whose governing quote is in the range. One quote counts per package."""
    suppliers: Annotated[int, Field(ge=0)]
    """Distinct supplier names among those quotes. Zero when no quote names its supplier."""
    projects: list[str]
    shortest: LeadTimePoint | None = None
    """The shortest lead time any quote offers."""
    typical_low: LeadTimePoint | None = None
    """The middle quote's shortest lead time (nearest-rank median)."""
    typical_high: LeadTimePoint | None = None
    """The middle quote's longest lead time (nearest-rank median)."""
    plan_for: LeadTimePoint | None = None
    """The longest lead time of nine quotes in ten (nearest-rank 90th percentile)."""
    longest: LeadTimePoint | None = None
    """The longest lead time any quote states."""
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    confidence_basis: list[str]
    summary: Annotated[str, Field(min_length=1)]
    handoff: Handoff | None = None
    quotes: Annotated[list[QuotedLeadTime], Field(min_length=1)]

    @model_validator(mode="after")
    def _status_matches_content(self) -> Self:
        points = (self.shortest, self.typical_low, self.typical_high, self.plan_for, self.longest)
        if self.status is LeadTimeStatus.OK:
            if any(point is None for point in points):
                raise ValueError("an ok range must give every point")
            if self.sample_size < MIN_QUOTES_FOR_RANGE:
                raise ValueError(f"an ok range needs at least {MIN_QUOTES_FOR_RANGE} quotes")
            weeks = [point.weeks for point in points if point is not None]
            if weeks != sorted(weeks):
                raise ValueError("the points of a range must be in order")
        else:
            if any(point is not None for point in points):
                raise ValueError("a needs_human range must give no point")
            if self.handoff is None:
                raise ValueError("a needs_human range must name a hand-off")
        if self.sample_size != len(self.quotes):
            raise ValueError("sample_size must count the quotes listed")
        return self


class SkippedQuote(_Frozen):
    """A quote left out of every range, and why."""

    project_id: str
    package_id: str
    doc_id: str | None = None
    """Empty when the package has no usable quote at all."""
    reason: Annotated[str, Field(min_length=1)]
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class LeadTimeComparison(_Frozen):
    """A package's own quote against the past quotes on the same basis.

    The comparison is advice for the person who checks the quote. It never replaces the
    quote: the release window is always computed from the package's own quote.
    """

    project_id: str
    package_id: str
    position: LeadTimePosition
    quoted: QuotedLeadTime | None = None
    package_type: PackageType
    clock_basis: ClockBasis | None = None
    week_type: WeekType | None = None
    past_quotes: Annotated[int, Field(ge=0)]
    """Past quotes on the same basis, the package's own quote left out."""
    past_quotes_longer: Annotated[int, Field(ge=0)]
    """How many of them state a longer longest lead time than this quote does."""
    note: Annotated[str, Field(min_length=1)]
    handoff: Handoff | None = None
    """Set when the quote is shorter than the history: who should confirm it, and how."""


class LeadTimeRequest(_Frozen):
    """Input of ``POST /v1/lead-time`` and the MCP tool ``estimate_lead_time``."""

    records: Annotated[list[PackageRecords], Field(min_length=1, max_length=MAX_LEAD_TIME_RECORDS)]
    """Package records exactly as ``ingest_documents`` returned them, from any projects."""
    as_of: AwareDatetime
    """Quotes dated after this moment are not known yet and are left out."""
    package_type: PackageType | None = None
    """Only this equipment type. Every type when omitted."""
    target: PackageRef | None = None
    """A package among ``records`` whose own quote is compared with the others."""


class LeadTimeResult(_Frozen):
    """Lead-time ranges by equipment type and basis, largest sample first."""

    as_of: AwareDatetime
    method: Annotated[str, Field(min_length=1)]
    """How the numbers are computed, in one paragraph."""
    ranges: list[LeadTimeRange] = Field(default_factory=list[LeadTimeRange])
    skipped: list[SkippedQuote] = Field(default_factory=list[SkippedQuote])
    comparison: LeadTimeComparison | None = None
    synthetic_data: bool


__all__ = [
    "MAX_LEAD_TIME_RECORDS",
    "MIN_QUOTES_FOR_RANGE",
    "LeadTimeComparison",
    "LeadTimePoint",
    "LeadTimePosition",
    "LeadTimeRange",
    "LeadTimeRequest",
    "LeadTimeResult",
    "LeadTimeStatus",
    "PackageRef",
    "QuotedLeadTime",
    "SkippedQuote",
]
