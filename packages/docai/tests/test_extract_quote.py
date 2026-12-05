"""Supplier quote extraction on both synthetic layouts and on quotes the generator never
made: lead-time range, week type, clock basis, validity, transit and Incoterms, and the
supplier question when the basis is not stated.

Generator labels give the printed facts of each committed quote. Tests may read them;
product code never does.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from releasegate_core.enums import ClockBasis, WeekType
from releasegate_core.records import Grounded, Quote
from releasegate_docai.extract.quote import QuoteExtraction, read_quote, supplier_question
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.pages import read_pdf

from .conftest import DATA, ROOT, text_pdf

PROJECTS = ("ALPHA", "BETA", "DELTA")


def _quotes(project: str) -> list[tuple[str, dict[str, str], str]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text("utf-8"))
    return [
        (doc["path"], doc["facts"], scenario["package_tag"])
        for scenario in labels["scenarios"]
        for doc in scenario["documents"]
        if doc["doc_type"] == "quote" and doc["copy_kind"] == "native"
    ]


def _read(data: bytes, file_name: str | None = None) -> QuoteExtraction:
    return read_quote(
        data, doc_id="doc_q", sha256=hashlib.sha256(data).hexdigest(), file_name=file_name
    )


def _quote(path: str) -> tuple[Quote, QuoteExtraction]:
    extraction = _read((DATA / path).read_bytes())
    assert extraction.quote is not None, extraction.issues
    return extraction.quote, extraction


def _grounded(quote: Quote) -> list[Grounded[Any]]:
    return [
        value
        for value in (
            quote.quote_number,
            quote.supplier_name,
            quote.quote_date,
            quote.package_tag,
            quote.lead_time_min_weeks,
            quote.lead_time_max_weeks,
            quote.week_type,
            quote.clock_basis,
            quote.validity_date,
            quote.transit_days,
            quote.incoterms,
        )
        if value is not None
    ]


CASES = [case for project in PROJECTS for case in _quotes(project)]


@pytest.mark.parametrize(("path", "facts", "tag"), CASES, ids=[c[0] for c in CASES])
def test_every_synthetic_quote_reads_its_printed_facts(
    path: str, facts: dict[str, str], tag: str
) -> None:
    quote, _ = _quote(path)
    assert quote.quote_number is not None
    assert quote.quote_number.value == facts["number"]
    assert quote.quote_date is not None
    assert quote.quote_date.value == date.fromisoformat(facts["issued"])
    assert quote.validity_date is not None
    assert quote.validity_date.value == date.fromisoformat(facts["valid_until"])
    assert quote.package_tag is not None
    assert quote.package_tag.value == tag
    assert quote.lead_time_min_weeks is not None
    assert quote.lead_time_max_weeks is not None
    assert quote.lead_time_min_weeks.value == Decimal(facts["lead_time_min_weeks"])
    assert quote.lead_time_max_weeks.value == Decimal(facts["lead_time_max_weeks"])
    week = None if facts["week_type"] == "unstated" else WeekType(facts["week_type"])
    basis = None if facts["lead_time_basis"] == "unstated" else ClockBasis(facts["lead_time_basis"])
    assert (quote.week_type.value if quote.week_type else None) == week
    assert (quote.clock_basis.value if quote.clock_basis else None) == basis
    transit = int(facts["transit_days"]) if facts["transit_days"] else None
    assert (quote.transit_days.value if quote.transit_days else None) == transit
    assert quote.incoterms is not None
    assert quote.supplier_name is not None
    # A question goes to the supplier exactly when the basis or the week type is unknown.
    assert (quote.supplier_question is not None) == (basis is None or week is None)
    assert (quote.ambiguities != []) == (basis is None or week is None)


@pytest.mark.parametrize("path", [c[0] for c in CASES])
def test_every_quote_citation_prints_its_value(path: str) -> None:
    data = (DATA / path).read_bytes()
    quote, _ = _quote(path)
    pages = read_pdf(data)
    for value in _grounded(quote):
        assert value.evidence.doc_id == "doc_q"
        assert value.evidence.sha256 == hashlib.sha256(data).hexdigest()
        assert value.evidence.page == 1
        assert value.evidence.bbox is not None
        assert is_grounded_in(value.evidence, pages), value.evidence.quote


def test_alpha_xfmr2_quote_has_no_basis_and_asks_the_supplier() -> None:
    quote, extraction = _quote("ALPHA/XFMR-2/Q-7731.pdf")
    assert quote.clock_basis is None
    assert quote.week_type is None
    assert quote.lead_time_min_weeks is not None
    assert quote.lead_time_min_weeks.evidence.quote == "30\u201336 weeks"
    assert len(quote.ambiguities) == 2
    assert quote.supplier_question == (
        "For quote Q-7731 (XFMR-2), please confirm in writing: (1) which event starts the "
        "lead time of 30\u201336 weeks: receipt of the purchase order (ARO), approval of the shop "
        "drawings, or release to manufacture; (2) whether the lead time of 30\u201336 weeks is in "
        "calendar weeks or working weeks."
    )
    reasons = {(i.field, i.reason) for i in extraction.issues}
    assert ("transit_days", "not_stated") in reasons
    assert ("lead_time", "qualified") in reasons


def test_beta_quote_without_week_type_keeps_its_basis_and_asks_about_weeks() -> None:
    quote, _ = _quote("BETA/XFMR-B1/TQ-5521.pdf")
    assert quote.clock_basis is not None
    assert quote.clock_basis.value is ClockBasis.FROM_DRAWING_APPROVAL
    assert quote.clock_basis.evidence.quote == "from return of approved submittals"
    assert quote.week_type is None
    assert quote.supplier_question is not None
    assert "calendar weeks or working weeks" in quote.supplier_question
    assert "which event" not in quote.supplier_question


def test_delta_quote_without_clock_basis_is_flagged() -> None:
    quote, _ = _quote("DELTA/XFMR-D110/SQ-4870.pdf")
    assert quote.week_type is not None
    assert quote.week_type.value is WeekType.CALENDAR
    assert quote.clock_basis is None
    assert quote.ambiguities == [
        "The quote gives a lead time of '30-38 calendar weeks' but does not say what event "
        "starts the clock."
    ]
    assert quote.supplier_question is not None
    assert "which event starts the lead time of 30-38 calendar weeks" in quote.supplier_question


def test_letter_layout_reads_reference_revision_and_letter_date() -> None:
    quote, _ = _quote("BETA/GEN-B1/GS-77120.pdf")
    assert quote.quote_number is not None
    assert quote.quote_number.value == "GS-77120"
    assert quote.quote_number.evidence.quote == "GS-77120/0"
    assert quote.quote_date is not None
    assert quote.quote_date.evidence.quote == "14 April 2026"
    assert quote.week_type is not None
    assert quote.week_type.value is WeekType.WORKING
    assert quote.incoterms is not None
    assert quote.incoterms.value == "FCA factory"


def _letter(*delivery: str) -> Quote:
    data = text_pdf(
        [
            "Northwind Power Equipment Ltd",
            "QUOTATION",
            "Quote No. NW-5512",
            "Date: 2026-04-01",
            "Equipment: SWGR-9 - 15 kV switchgear",
            *delivery,
            "Prices valid until 2026-07-01.",
            "Delivery terms: FOB origin",
        ]
    )
    extraction = _read(data)
    assert extraction.quote is not None
    return extraction.quote


@pytest.mark.parametrize(
    ("sentence", "basis"),
    [
        ("Lead time: 18-22 calendar weeks after receipt of order.", ClockBasis.ARO),
        ("Lead time: 18-22 calendar weeks from receipt of PO.", ClockBasis.ARO),
        (
            "Lead time: 18-22 calendar weeks following approval of shop drawings.",
            ClockBasis.FROM_DRAWING_APPROVAL,
        ),
        (
            "Lead time: 18-22 calendar weeks after drawing approval.",
            ClockBasis.FROM_DRAWING_APPROVAL,
        ),
        ("Lead time: 18-22 calendar weeks from release for production.", ClockBasis.FROM_RELEASE),
    ],
)
def test_each_stated_basis_is_read_from_its_wording(sentence: str, basis: ClockBasis) -> None:
    quote = _letter(sentence)
    assert quote.clock_basis is not None
    assert quote.clock_basis.value is basis
    assert quote.ambiguities == []
    assert quote.supplier_question is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Lead time: 18-22 calendar weeks after approval.",
        "Lead time: 18-22 calendar weeks from release.",
        "Lead time: 18-22 calendar weeks ARO or after approval of drawings.",
        "Lead time: 18-22 calendar weeks after award.",
    ],
)
def test_a_vague_or_double_basis_is_never_assigned(sentence: str) -> None:
    quote = _letter(sentence)
    assert quote.clock_basis is None
    assert quote.ambiguities
    assert quote.supplier_question is not None
    assert "which event starts the lead time of 18-22 calendar weeks" in quote.supplier_question


def test_weeks_of_an_unknown_kind_are_ambiguous() -> None:
    quote = _letter("Lead time: 20 production weeks after release to manufacture.")
    assert quote.lead_time_min_weeks is not None
    assert quote.lead_time_max_weeks is not None
    assert quote.lead_time_min_weeks.value == quote.lead_time_max_weeks.value == Decimal(20)
    assert quote.week_type is None
    assert quote.clock_basis is not None
    assert any("does not say plainly" in a for a in quote.ambiguities)


def test_two_different_lead_times_are_conflicting() -> None:
    data = text_pdf(
        [
            "Quote No. NW-5513",
            "Lead time: 18-22 calendar weeks ARO.",
            "Delivery: 20-24 calendar weeks ARO.",
        ]
    )
    extraction = _read(data)
    assert extraction.quote is not None
    quote = extraction.quote
    assert quote.lead_time_min_weeks is None
    assert quote.clock_basis is None
    assert ("lead_time", "conflicting") in {(i.field, i.reason) for i in extraction.issues}
    assert quote.supplier_question is not None


def test_missing_lead_time_and_relative_validity_are_issues() -> None:
    data = text_pdf(["Quote No. NW-5514", "Date: 2026-04-01", "This offer is valid for 60 days."])
    extraction = _read(data)
    assert extraction.quote is not None
    quote = extraction.quote
    assert quote.lead_time_min_weeks is None
    assert quote.validity_date is None
    reasons = {(i.field, i.reason) for i in extraction.issues}
    assert {("lead_time", "missing"), ("validity_date", "relative")} <= reasons
    assert quote.supplier_question == (
        "For quote NW-5514, please confirm in writing the lead time in weeks and the event "
        "that starts it: receipt of the purchase order (ARO), approval of the shop drawings, "
        "or release to manufacture."
    )


def test_a_document_that_is_not_a_quote_gives_no_quote() -> None:
    extraction = _read(text_pdf(["Minutes of the coordination meeting", "No actions."]))
    assert extraction.quote is None
    assert ("quote", "not_a_quote") in {(i.field, i.reason) for i in extraction.issues}


def test_unknown_file_gives_no_quote_and_an_issue() -> None:
    extraction = _read(b"PK\x03\x04 not a pdf", file_name="schedule.xlsx")
    assert extraction.quote is None
    assert [(i.field, i.reason) for i in extraction.issues] == [("document", "unreadable")]


def test_supplier_question_is_none_when_nothing_is_missing() -> None:
    question = supplier_question(
        "Q-1", "SWGR-A", "38-44 calendar weeks", basis_missing=False, week_type_missing=False
    )
    assert question is None
