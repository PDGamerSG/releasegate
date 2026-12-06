from __future__ import annotations

import io

import pytest
from pydantic import ValidationError
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from releasegate_docai.pages import Page, Word, read_pdf

from .conftest import DATA, document, needs_ocr, text_pdf

TOLERANCE = 2.0

PLACED = [
    ("Helvetica", 10, 72.0, 700.0, "PURCHASE"),
    ("Helvetica", 10, 140.0, 700.0, "ORDER"),
    ("Helvetica-Bold", 14, 300.0, 500.0, "4000"),
    ("Times-Roman", 9, 400.0, 120.5, "Rev.3"),
]


def _placed_pdf() -> bytes:
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=LETTER, invariant=True)
    for font, size, x, y, text in PLACED:
        canvas.setFont(font, size)
        canvas.drawString(x, y, text)
    canvas.showPage()
    canvas.setPageSize(A4)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(50, 50, "second")
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def test_words_sit_where_they_were_drawn() -> None:
    pages = read_pdf(_placed_pdf())
    assert [p.number for p in pages] == [1, 2]
    first = pages[0]
    assert (first.width, first.height) == pytest.approx(LETTER)
    by_text = {w.text: w for w in first.words}
    for font, size, x, y, text in PLACED:
        word = by_text[text]
        baseline = LETTER[1] - y  # top-left origin
        x0, y0, x1, y1 = word.bbox
        assert x0 == pytest.approx(x, abs=TOLERANCE)
        assert x1 == pytest.approx(x + stringWidth(text, font, size), abs=TOLERANCE)
        assert y0 < baseline < y1
        assert y1 - baseline <= 0.35 * size + TOLERANCE
        assert baseline - y0 <= size + TOLERANCE
    assert pages[1].height == pytest.approx(A4[1])
    assert [w.text for w in pages[1].words] == ["second"]


def test_words_keep_reading_order_and_lines() -> None:
    page = read_pdf(_placed_pdf())[0]
    assert [w.text for w in page.words] == ["PURCHASE", "ORDER", "4000", "Rev.3"]
    assert page.words[0].line == page.words[1].line
    assert page.text().splitlines()[0] == "PURCHASE ORDER"
    assert page.has_text_layer


def test_a_committed_purchase_order_reads_its_number_inside_the_page() -> None:
    pages = read_pdf(document("ALPHA/SWGR-A/PO-ALPHA-1001_rev0.pdf"))
    words = [w for p in pages for w in p.words]
    assert any(w.text == "PO-ALPHA-1001" for w in words)
    for page in pages:
        for word in page.words:
            x0, y0, x1, y1 = word.bbox
            assert 0 <= x0 <= x1 <= page.width + TOLERANCE
            assert 0 <= y0 <= y1 <= page.height + TOLERANCE
            assert word.confidence == 1.0


def test_an_image_only_scan_has_no_text_layer() -> None:
    scans = sorted(DATA.glob("*/*/*_scanned.pdf"))
    assert scans
    pages = read_pdf(scans[0].read_bytes(), ocr_pages=False)
    assert pages
    assert not any(p.has_text_layer for p in pages)
    assert all(p.words == [] for p in pages)


@needs_ocr
def test_a_scan_is_read_by_ocr_with_word_confidence_and_page_boxes() -> None:
    data = (DATA / "EPSILON/SWGR-E101/262300-101_RevA_reviewed_scanned.pdf").read_bytes()
    pages = read_pdf(data)
    assert [p.source for p in pages] == ["ocr", "ocr"]
    assert not any(p.has_text_layer for p in pages)
    first = pages[0]
    lines = first.text().splitlines()
    assert "TECHNICAL DATA SUBMITTAL" in lines
    assert "Main bus ampacity 4000 A" in lines  # label and value join into one row
    assert any(line.endswith("SHOP DRAWING REVIEW") for line in lines)
    for word in first.words:
        x0, y0, x1, y1 = word.bbox
        assert 0 <= x0 <= x1 <= first.width + TOLERANCE
        assert 0 <= y0 <= y1 <= first.height + TOLERANCE
        assert 0 <= word.confidence <= 1
    assert min(w.confidence for w in first.words) < 1.0


def test_with_ocr_off_a_scan_keeps_no_words(no_ocr: None) -> None:
    data = (DATA / "EPSILON/SWGR-E101/262300-101_RevA_reviewed_scanned.pdf").read_bytes()
    assert all(p.words == [] for p in read_pdf(data))


def test_bad_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="not a readable PDF"):
        read_pdf(b"%PDF-1.4 truncated")
    with pytest.raises(ValidationError):
        Word(text="", bbox=(0, 0, 1, 1), block=0, line=0)
    with pytest.raises(ValidationError):
        Word(text="x", bbox=(5, 0, 1, 1), block=0, line=0)
    with pytest.raises(ValidationError):
        Page(number=0, width=10, height=10, words=[])


def test_alpha_pdfs_all_read() -> None:
    pdfs = sorted((DATA / "ALPHA").glob("*/*.pdf"))
    assert len(pdfs) > 20
    native = [p for p in pdfs if "_scanned" not in p.name and "_fax" not in p.name]
    for path in native:
        pages = read_pdf(path.read_bytes())
        assert pages, path.name
        assert pages[0].has_text_layer, path.name


def test_a_diagonal_watermark_does_not_merge_the_lines_it_crosses() -> None:
    body = [f"Body line {number} text" for number in range(12)]
    (read,) = read_pdf(text_pdf(body, watermark="ON HOLD"))
    lines = [" ".join(w.text for w in line) for line in read.lines()]
    assert [t for t in lines if t.startswith("Body")] == body
    assert {"ON", "HOLD"} <= set(lines)
