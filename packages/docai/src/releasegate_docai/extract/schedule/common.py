"""What the schedule readers share: citations into structured files, unit conversion from
hours to working days, package tags, and required-on-site milestones.

Structured files hold each value in one named field, so a value is grounded by citing
that field and quoting its text exactly; the value is computed from the quoted text and
nothing else. A conversion that does not come out exact (``28`` hours of float on an
8-hour calendar) is an issue, never rounded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from releasegate_core.enums import ExtractionMethod
from releasegate_core.evidence import Evidence
from releasegate_core.records import ExtractionIssue, Grounded

TAG = re.compile(r"^(?P<tag>[A-Z]{2,6}-[A-Z0-9]{1,6}(?:-[A-Z0-9]{1,6})?)(?=[\s:])")
"""A package tag at the start of an activity name: ``SWGR-A 480V main switchgear: ...``."""

ROS_WORDS = re.compile(
    r"\bROS\b|required[\s-]+on[\s-]+site|\bdeliver(?:ed|y)?\b|\bon[\s-]+site\b", re.IGNORECASE
)
"""Words that mark a delivery or required-on-site milestone."""

_DATE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2})?)?$")


@dataclass(slots=True)
class Citer:
    """Builds citations into one structured file and collects the issues met."""

    doc_id: str
    sha256: str
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])

    def issue(self, name: str, reason: str, detail: str) -> None:
        self.issues.append(
            ExtractionIssue(doc_id=self.doc_id, field=name, reason=reason, detail=detail)
        )

    def evidence(
        self,
        quote: str,
        *,
        sheet: str | None = None,
        row: int | None = None,
        column: str | None = None,
        locator: str | None = None,
    ) -> Evidence:
        return Evidence(
            doc_id=self.doc_id,
            sha256=self.sha256,
            sheet=sheet,
            row=row,
            column=column,
            locator=locator,
            quote=quote,
            method=ExtractionMethod.SCHEDULE,
        )


def field_date(text: str) -> date | None:
    """The day of a schedule timestamp (``2027-11-15 17:00``, ``2027-11-15T17:00:00``)."""
    match = _DATE.match(text.strip())
    if match is None:
        return None
    try:
        return datetime.strptime(match.group("date"), "%Y-%m-%d").date()
    except ValueError:
        return None


def whole_days(amount: str | Decimal, per_day: Decimal) -> int | None:
    """``amount`` divided by ``per_day`` when that is a whole number, else ``None``."""
    try:
        value = Decimal(amount) if isinstance(amount, str) else amount
    except InvalidOperation:
        return None
    if per_day <= 0:
        return None
    days = value / per_day
    if days != days.to_integral_value():
        return None
    return int(days)


def package_tag(name: Grounded[str]) -> Grounded[str] | None:
    """The package tag an activity name starts with, cited by the same field."""
    match = TAG.match(name.value)
    if match is None:
        return None
    evidence = name.evidence.model_copy(update={"quote": match.group("tag")})
    return Grounded[str](value=match.group("tag"), evidence=evidence)


def is_delivery(name: str, code: str) -> bool:
    """Whether an activity is a delivery or required-on-site milestone."""
    return bool(ROS_WORDS.search(name) or ROS_WORDS.search(code.replace("-", " ")))


__all__ = [
    "ROS_WORDS",
    "TAG",
    "Citer",
    "field_date",
    "is_delivery",
    "package_tag",
    "whole_days",
]
