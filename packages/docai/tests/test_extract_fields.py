"""The label finder and the field reader that every extractor shares."""

from __future__ import annotations

import hashlib

from releasegate_docai.extract.labels import DocumentText, Located, normalize_label
from releasegate_docai.extract.reader import FieldReader, Signal
from releasegate_docai.pages import read_pdf
from releasegate_docai.tables import extract_tables

from .conftest import DATA, text_pdf


def _reader(data: bytes, labels: tuple[str, ...] = ()) -> FieldReader:
    pages = read_pdf(data)
    return FieldReader(
        pages, extract_tables(data, pages), "doc_x", hashlib.sha256(data).hexdigest(), labels
    )


def test_labels_compare_without_case_or_punctuation() -> None:
    assert normalize_label("Order No.") == normalize_label("ORDER NO:") == "order no"
    assert normalize_label("Seller's representative:") == "seller s representative"
    assert normalize_label("PO #") == "po"


def test_a_value_is_found_beside_its_label_or_below_a_heading() -> None:
    data = (DATA / "ALPHA/SWGR-A/PO-ALPHA-1001_rev3.pdf").read_bytes()
    pages = read_pdf(data)
    text = DocumentText(pages, extract_tables(data, pages), ["Vendor", "Buyer contact"])
    assert [v.text for v in text.cell_values(["PO Number"])] == ["PO-ALPHA-1001"]
    # "Vendor" heads a column; its right neighbour is another heading.
    (vendor,) = text.cell_values(["vendor"], first_line_only=True)
    assert vendor.text == "Thornbury Cross Energy Apparatus"
    # "Rev" heads the revision history and names a column, not one value.
    assert text.cell_values(["Rev"]) == []


def test_signals_that_agree_are_kept_with_a_citation() -> None:
    reader = _reader(text_pdf(["Revision: 3", "Rev 3"]))
    where = reader.text.lines[0].located
    kept = reader.agreed("revision", [Signal("3", "3", where), Signal("3", "3", where)])
    assert kept is not None
    assert kept.evidence.quote == "3"
    assert reader.issues == []


def test_signals_that_disagree_or_are_missing_become_issues() -> None:
    reader = _reader(text_pdf(["Revision: 3", "Rev 4"]))
    first, second = (line.located for line in reader.text.lines)
    assert reader.agreed("revision", [Signal("3", "3", first), Signal("4", "4", second)]) is None
    assert reader.agreed("status", []) is None
    assert [(i.field, i.reason) for i in reader.issues] == [
        ("revision", "conflicting"),
        ("status", "missing"),
    ]


def test_a_value_the_page_does_not_print_is_dropped() -> None:
    reader = _reader(text_pdf(["Main bus 3000 A"]))
    where = reader.text.lines[0].located
    assert reader.keep("4000 A", "4000 A", where, "attributes.main_bus_ampacity") is None
    assert [(i.field, i.reason) for i in reader.issues] == [
        ("attributes.main_bus_ampacity", "not_grounded")
    ]
    assert reader.report.total_dropped == 1


def test_value_kept_only_inside_its_region() -> None:
    reader = _reader(text_pdf(["Main bus 3000 A", "Spare bus 4000 A"]))
    first = reader.text.lines[0].located
    assert reader.keep("4000 A", "4000 A", first, "main_bus") is None
    elsewhere = Located("4000 A", first.page, reader.text.lines[1].located.bbox)
    assert reader.keep("4000 A", "4000 A", elsewhere, "main_bus") is not None
