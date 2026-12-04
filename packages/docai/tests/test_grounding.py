"""The grounding guard keeps a value only when the document prints it."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from releasegate_core.enums import ExtractionMethod
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_docai.grounding import (
    NOT_GROUNDED,
    GroundingReport,
    SourcePages,
    comparable,
    find_spans,
    ground,
    ground_text,
    is_grounded_in,
)
from releasegate_docai.pages import Page, Word, read_pdf

ROOT = Path(__file__).resolve().parents[3]
PO_REV3 = ROOT / "data" / "synthetic" / "ALPHA" / "SWGR-A" / "PO-ALPHA-1001_rev3.pdf"


@pytest.fixture(scope="module")
def po() -> SourcePages:
    data = PO_REV3.read_bytes()
    return SourcePages("po-rev3", hashlib.sha256(data).hexdigest(), read_pdf(data))


def page_of(*lines: str, confidence: float = 1.0, source: str = "text_layer") -> Page:
    words: list[Word] = []
    for number, line in enumerate(lines):
        x = 72.0
        for text in line.split():
            width = 6.0 * len(text)
            y = 100.0 + 14.0 * number
            words.append(
                Word(
                    text=text,
                    bbox=(x, y, x + width, y + 10),
                    block=0,
                    line=number,
                    confidence=confidence,
                )
            )
            x += width + 4
    return Page(number=1, width=612, height=792, words=words, source=source)  # type: ignore[arg-type]


def source_of(*pages: Page) -> SourcePages:
    return SourcePages("doc-1", "0" * 64, list(pages))


def test_printed_value_is_kept_with_the_page_quote(po: SourcePages) -> None:
    result = ground(
        Decimal(4000), "4000 A", po, "main_bus_ampacity", unit="A", near="Main bus ampacity"
    )
    assert isinstance(result, Grounded)
    assert result.value == Decimal(4000)
    assert result.evidence.quote == "4000 A"
    assert result.evidence.page == 1
    assert result.evidence.bbox is not None
    assert result.evidence.method is ExtractionMethod.NATIVE_TEXT
    assert result.confidence == 1.0


def test_label_proximity_picks_the_value_after_the_label(po: SourcePages) -> None:
    result = ground("4000AF", "4000AF", po, "main_breaker_frame", near="Main breaker frame")
    assert isinstance(result, Grounded)
    label = find_spans("Main breaker frame", po.pages, page=result.evidence.page)[0]
    assert result.evidence.bbox is not None
    assert abs(result.evidence.bbox[1] - label.bbox[1]) < 4


@pytest.mark.parametrize(
    "invented",
    [
        "3300 A",  # wrong digits
        "4000AF/3200AT",  # a plausible combination that is not printed
        "Model TX-9000",  # a model number that does not exist
        "PO-ALPHA-1002",  # a neighbouring PO number
        "42 kAIC",  # a rating from another package
        "2026-10-20",  # one day off
    ],
)
def test_invented_values_are_dropped(po: SourcePages, invented: str) -> None:
    report = GroundingReport()
    result = ground(invented, invented, po, "field", report=report)
    assert isinstance(result, ExtractionIssue)
    assert result.reason == NOT_GROUNDED
    assert report.total_dropped == 1
    assert report.kept_rate == 0.0


def test_unit_equivalent_forms_are_kept_with_the_printed_quote() -> None:
    src = source_of(page_of("Short-circuit rating 65,000 A", "Bus 3,200A"))
    rating = ground(Decimal(65000), "65 kA", src, "sccr")
    assert isinstance(rating, Grounded)
    assert rating.evidence.quote == "65,000 A"
    bus = ground(Decimal(3200), "3200 A", src, "bus")
    assert isinstance(bus, Grounded)
    assert bus.evidence.quote == "3,200A"


def test_a_number_never_matches_a_different_number() -> None:
    src = source_of(page_of("Main bus 3200 A", "Model 40H2"))
    assert isinstance(ground("32000 A", "32000 A", src, "bus"), ExtractionIssue)
    assert isinstance(ground("40H", "40H", src, "model"), ExtractionIssue)
    assert isinstance(ground("320", "320", src, "bus"), ExtractionIssue)


def test_whitespace_case_and_dashes_are_normalized() -> None:
    src = source_of(page_of("Submittal 26–23–00-003 revision b"))  # noqa: RUF001
    result = ground("26-23-00-003", "26-23-00-003", src, "submittal")
    assert isinstance(result, Grounded)
    assert result.evidence.quote == "26–23–00-003"  # noqa: RUF001
    assert isinstance(ground("B", "Revision B", src, "rev"), Grounded)


def test_value_inside_a_longer_token_is_not_matched() -> None:
    src = source_of(page_of("Tag SWGR-A"))
    assert isinstance(ground("A", "A", src, "revision"), ExtractionIssue)


def test_span_wrapping_across_lines_is_found() -> None:
    src = source_of(page_of("Main breaker 4000AF/", "4000AT drawout"))
    result = ground("x", "4000AF/4000AT", src, "frame_trip")
    assert isinstance(result, Grounded)
    assert result.evidence.bbox is not None
    assert result.evidence.bbox[3] > 114


def test_ocr_confidence_and_method_carry_through() -> None:
    src = source_of(page_of("Disposition APPROVED AS NOTED", confidence=0.71, source="ocr"))
    result = ground("approved_as_noted", "APPROVED AS NOTED", src, "disposition")
    assert isinstance(result, Grounded)
    assert result.confidence == pytest.approx(0.71)
    assert result.evidence.method is ExtractionMethod.OCR


def test_region_and_page_restrict_the_search(po: SourcePages) -> None:
    assert isinstance(ground("x", "PO-ALPHA-1001", po, "po", page=1), Grounded)
    assert isinstance(
        ground("x", "PO-ALPHA-1001", po, "po", region=(0, 700, 10, 710)), ExtractionIssue
    )


def test_empty_printed_text_is_never_kept(po: SourcePages) -> None:
    assert isinstance(ground("x", "  ", po, "blank"), ExtractionIssue)


def test_plain_text_grounding_quotes_the_source_exactly() -> None:
    body = "Note 2 is closed. Approved by B. Zielinski on 2026-09-14."
    kept = ground_text(
        date(2026, 9, 14),
        "2026-09-14",
        body,
        doc_id="e-1",
        sha256="1" * 64,
        locator="body",
        name="d",
    )
    assert isinstance(kept, Grounded)
    assert kept.evidence.quote == "2026-09-14"
    assert kept.evidence.locator == "body"
    dropped = ground_text(
        "x", "2026-09-15", body, doc_id="e-1", sha256="1" * 64, locator="body", name="d"
    )
    assert isinstance(dropped, ExtractionIssue)


def test_existing_citations_can_be_checked(po: SourcePages) -> None:
    kept = ground("x", "Silver-plated copper", po, "bus_material")
    assert isinstance(kept, Grounded)
    assert is_grounded_in(kept.evidence, po.pages)
    moved = kept.evidence.model_copy(update={"quote": "Tin-plated copper"})
    assert not is_grounded_in(moved, po.pages)


def test_report_counts_per_field() -> None:
    report = GroundingReport()
    report.record("a", kept=True)
    report.record("a", kept=False)
    report.record("b", kept=True)
    assert report.total_proposed == 3
    assert report.kept["a"] == 1
    assert report.dropped["a"] == 1
    assert report.kept_rate == pytest.approx(2 / 3)


WORDS = st.lists(
    st.sampled_from(["Main", "bus", "3200", "A", "Rev", "B", "kAIC", "65", "480Y/277V", "Drawout"]),
    min_size=1,
    max_size=12,
)


@settings(max_examples=200, deadline=None)
@given(
    page_words=WORDS,
    candidate=st.lists(
        st.sampled_from(["3300", "Q", "4000AF", "12", "Fixed"]), min_size=1, max_size=3
    ),
)
def test_values_absent_from_the_page_are_never_kept(
    page_words: list[str], candidate: list[str]
) -> None:
    page = page_of(" ".join(page_words))
    value = " ".join(candidate)
    result = ground(value, value, source_of(page), "field")
    page_tokens = comparable(page.text())
    wanted = comparable(value)
    present = any(
        page_tokens[i : i + len(wanted)] == wanted
        for i in range(len(page_tokens) - len(wanted) + 1)
    )
    if not present:
        assert isinstance(result, ExtractionIssue)
