"""Synthetic supplier quotes with lead times.

The release window starts from the supplier's lead time, so the quote's wording matters:
a range ("38-44 weeks"), the event that starts the clock (receipt of order, drawing
approval, or release to manufacture), and whether weeks are calendar or working weeks.
When a quote does not say what starts the clock, the honest answer is a question to the
supplier (SPEC §18 case 8). Each basis has several wordings so that extraction cannot rely
on one phrase.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Spacer

from releasegate_core.enums import ClockBasis, PackageType, WeekType
from releasegate_synth.documents.pdf import (
    HELVETICA,
    TIMES,
    Styles,
    available_width,
    render_pdf,
)
from releasegate_synth.documents.po import POLine
from releasegate_synth.registry import SyntheticOrganization, SyntheticPerson


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


BASIS_WORDINGS: dict[ClockBasis, tuple[str, ...]] = {
    ClockBasis.ARO: (
        "{weeks} ARO",
        "{weeks} after receipt of order",
        "{weeks} from receipt of purchase order",
    ),
    ClockBasis.FROM_DRAWING_APPROVAL: (
        "{weeks} after receipt of approved drawings",
        "{weeks} from return of approved submittals",
        "shipment {weeks} after drawing approval",
    ),
    ClockBasis.FROM_RELEASE: (
        "{weeks} after release to manufacture",
        "{weeks} from written release for fabrication",
        "{weeks} after receipt of release to manufacture",
    ),
    ClockBasis.UNSTATED: (
        "{weeks}",
        "estimated {weeks}",
        "approximately {weeks}, subject to factory loading",
    ),
}
"""``{weeks}`` is replaced by the range and week type, such as ``38-44 calendar weeks``."""

WEEK_WORDS: dict[WeekType, tuple[str, ...]] = {
    WeekType.CALENDAR: ("calendar weeks", "calendar weeks", "weeks (calendar)"),
    WeekType.WORKING: ("working weeks", "business weeks", "weeks (working)"),
    WeekType.UNSTATED: ("weeks", "wks", "weeks"),
}

EN_DASH = chr(0x2013)

RANGE_STYLES: tuple[str, ...] = ("{lo}-{hi}", "{lo} to {hi}", "{lo}" + EN_DASH + "{hi}")


class LeadTime(_Model):
    min_weeks: Annotated[int, Field(ge=1, le=156)]
    max_weeks: Annotated[int, Field(ge=1, le=156)]
    basis: ClockBasis
    week_type: WeekType
    wording: Annotated[int, Field(ge=0, le=2)] = 0
    """Which of the three wordings to print."""

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.max_weeks < self.min_weeks:
            raise ValueError("max_weeks is below min_weeks")
        return self

    def text(self) -> str:
        if self.min_weeks == self.max_weeks:
            span = str(self.min_weeks)
        else:
            span = RANGE_STYLES[self.wording].format(lo=self.min_weeks, hi=self.max_weeks)
        weeks = f"{span} {WEEK_WORDS[self.week_type][self.wording]}"
        phrase = BASIS_WORDINGS[self.basis][self.wording].format(weeks=weeks)
        return phrase[0].upper() + phrase[1:]


class QuoteLayout(StrEnum):
    A = "a"
    """Form quotation with a commercial terms table."""
    B = "b"
    """Letter quotation on A4 with terms in running text."""


class Quote(_Model):
    synthetic: Literal[True] = True
    number: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
    revision: Annotated[int, Field(ge=0)] = 0
    issued: date
    valid_until: date
    vendor: SyntheticOrganization
    vendor_contact: SyntheticPerson
    customer: SyntheticOrganization
    customer_contact: SyntheticPerson
    project_name: str
    package_tag: str
    package_type: PackageType
    package_title: str
    lines: Annotated[list[POLine], Field(min_length=1)]
    lead_time: LeadTime
    transit_days: Annotated[int, Field(ge=0, le=120)] | None = None
    """``None`` means the quote is silent on transit."""
    incoterm: str = "FCA factory"
    factory_calendar_note: str | None = None
    notes: tuple[str, ...] = ()
    currency: Literal["USD", "EUR", "INR"] = "USD"

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.valid_until < self.issued:
            raise ValueError("valid_until is before issued")
        return self

    @property
    def total(self) -> Decimal:
        return sum((line.extended for line in self.lines), Decimal(0))


def _money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def _transit(quote: Quote) -> str:
    if quote.transit_days is None:
        return "Not included; to be confirmed"
    return f"{quote.transit_days} calendar days"


def _layout_a(quote: Quote) -> bytes:
    styles = Styles(HELVETICA, base_size=9)
    width = available_width(LETTER)
    story: list[Flowable] = [
        styles.para(quote.vendor.name, size=14, bold=True),
        styles.para("QUOTATION", size=16, bold=True, align=TA_RIGHT, space_after=6),
        styles.grid_table(
            [
                [
                    "Quote No.",
                    f"{quote.number} rev {quote.revision}",
                    "Date",
                    quote.issued.isoformat(),
                ],
                ["Customer", quote.customer.name, "Valid until", quote.valid_until.isoformat()],
                ["Attention", quote.customer_contact.name, "Project", quote.project_name],
                [
                    "Equipment",
                    f"{quote.package_tag} - {quote.package_title}",
                    "Prepared by",
                    quote.vendor_contact.name,
                ],
            ],
            [width * 0.14, width * 0.38, width * 0.14, width * 0.34],
            header=False,
        ),
        Spacer(1, 4 * mm),
        styles.grid_table(
            [["Item", "Description", "Qty", "Unit price", "Extended"]]
            + [
                [
                    str(line.line),
                    line.description,
                    f"{line.quantity.normalize():f} {line.unit}",
                    _money(line.unit_price, quote.currency),
                    _money(line.extended, quote.currency),
                ]
                for line in quote.lines
            ]
            + [["", "Total", "", "", _money(quote.total, quote.currency)]],
            [width * 0.07, width * 0.45, width * 0.1, width * 0.19, width * 0.19],
        ),
        Spacer(1, 4 * mm),
        styles.para("Commercial terms", size=10, bold=True, space_after=2),
        styles.grid_table(
            [
                ["Lead time", quote.lead_time.text()],
                ["Delivery terms", quote.incoterm],
                ["Transit time", _transit(quote)],
                ["Factory calendar", quote.factory_calendar_note or "Standard working calendar"],
                ["Validity", f"Prices valid until {quote.valid_until.isoformat()}"],
            ],
            [width * 0.25, width * 0.75],
            header=False,
        ),
    ]
    if quote.notes:
        story += [Spacer(1, 4 * mm), styles.para("Notes", size=10, bold=True, space_after=2)]
        story += [styles.para(f"{n}. {note}") for n, note in enumerate(quote.notes, 1)]
    return render_pdf(
        story,
        title=f"Quotation {quote.number}",
        author=quote.vendor.name,
        subject=f"Synthetic quotation for {quote.package_tag}",
        page_size=LETTER,
        fonts=HELVETICA,
    )


def _long(day: date) -> str:
    return f"{day.day} {day:%B} {day.year}"


def _layout_b(quote: Quote) -> bytes:
    styles = Styles(TIMES, base_size=10.5)
    lead = quote.lead_time.text()
    transit = (
        f"Transit to site is about {quote.transit_days} days."
        if quote.transit_days is not None
        else "Freight is excluded and transit time will be confirmed at order."
    )
    story: list[Flowable] = [
        styles.para(quote.vendor.name, size=13, bold=True),
        styles.para(quote.vendor.city, size=9, space_after=8),
        styles.para(_long(quote.issued)),
        styles.para(f"Our reference: {quote.number}/{quote.revision}", space_after=6),
        styles.para(f"{quote.customer_contact.name}, {quote.customer.name}", space_after=6),
        styles.para(
            f"Subject: {quote.project_name}, {quote.package_tag} {quote.package_title}",
            bold=True,
            space_after=6,
        ),
        styles.para(
            f"Thank you for your enquiry. We are pleased to offer the equipment below for a "
            f"total of {_money(quote.total, quote.currency)}, {quote.incoterm}.",
            space_after=4,
        ),
    ]
    story += [
        styles.para(
            f"Item {line.line}: {line.description}, quantity {line.quantity.normalize():f} "
            f"{line.unit}, {_money(line.extended, quote.currency)}."
        )
        for line in quote.lines
    ]
    story += [
        Spacer(1, 3 * mm),
        styles.para(f"Delivery: {lead}. {transit}", space_after=4),
    ]
    if quote.factory_calendar_note:
        story.append(styles.para(quote.factory_calendar_note, space_after=4))
    story += [styles.para(note, space_after=4) for note in quote.notes]
    story += [
        styles.para(f"This offer is valid until {_long(quote.valid_until)}.", space_after=10),
        styles.para("Yours faithfully,"),
        styles.para(quote.vendor_contact.name, bold=True),
        styles.para(quote.vendor_contact.title),
    ]
    return render_pdf(
        story,
        title=f"Quotation {quote.number}",
        author=quote.vendor.name,
        subject=f"Synthetic quotation letter for {quote.package_tag}",
        page_size=A4,
        fonts=TIMES,
        margins_mm=22,
    )


def render_quote(quote: Quote, layout: QuoteLayout = QuoteLayout.A) -> bytes:
    return _layout_a(quote) if layout is QuoteLayout.A else _layout_b(quote)
