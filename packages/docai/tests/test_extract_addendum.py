"""Addenda: number, issue date, affected types and changed requirements, every value cited."""

from __future__ import annotations

import hashlib
from datetime import date

import pytest

from releasegate_core.enums import ExtractionMethod, PackageType
from releasegate_docai.extract.addendum import AddendumExtraction, read_addendum

from .conftest import document, needs_ocr, text_pdf


def _read(data: bytes) -> AddendumExtraction:
    return read_addendum(data, doc_id="doc_add", sha256=hashlib.sha256(data).hexdigest())


@pytest.mark.parametrize(
    ("path", "number", "issued", "kind", "key", "value"),
    [
        (
            "DELTA/SWBD-D113/Addendum_02_SWBD-D113.pdf",
            "2",
            date(2026, 8, 27),
            PackageType.SWITCHBOARD,
            "interrupting_rating",
            "65 kAIC",
        ),
        (
            "BETA/XFMR-B1/Addendum_03_XFMR-B1.pdf",
            "3",
            date(2026, 10, 5),
            PackageType.TRANSFORMER,
            "impedance",
            "6.5%",
        ),
    ],
)
def test_a_native_addendum_reads_every_field_with_citations(
    path: str, number: str, issued: date, kind: PackageType, key: str, value: str
) -> None:
    result = _read(document(path))
    addendum = result.addendum
    assert addendum is not None, [i.detail for i in result.issues]
    assert result.issues == []
    assert addendum.number.value == number
    assert addendum.number.evidence.page == 1
    assert addendum.issue_date is not None
    assert addendum.issue_date.value == issued
    assert addendum.affected_package_types == [kind]
    assert addendum.affected_evidence is not None
    assert addendum.affected_evidence.quote == kind.value
    assert set(addendum.changes) == {key}
    assert addendum.changes[key].value == value
    assert addendum.changes[key].evidence.quote == value
    assert addendum.changes[key].evidence.bbox is not None
    assert addendum.summary is not None


def test_a_fax_with_no_text_layer_gives_no_addendum_without_ocr(no_ocr: None) -> None:
    result = _read(document("EPSILON/SWGR-E110/Addendum_03_SWGR-E110_fax.pdf"))
    assert result.addendum is None
    assert [(i.field, i.reason) for i in result.issues] == [("document", "not_an_addendum")]


@needs_ocr
def test_a_fax_is_read_by_ocr_and_cited_as_ocr() -> None:
    result = _read(document("EPSILON/SWGR-E110/Addendum_03_SWGR-E110_fax.pdf"))
    addendum = result.addendum
    assert addendum is not None
    assert addendum.number.value == "3"
    assert addendum.number.evidence.method is ExtractionMethod.OCR
    assert addendum.affected_package_types == [PackageType.SWITCHGEAR]
    assert "interrupting_rating" in addendum.changes or ("changes", "missing") in {
        (i.field, i.reason) for i in result.issues
    }


def test_a_type_word_that_names_no_type_leaves_the_types_unstated() -> None:
    data = text_pdf(
        [
            "ADDENDUM NO. 5",
            "Issued September 1, 2026",
            "Applies to: PNL-7 (lighting panel)",
        ]
    )
    result = _read(data)
    assert result.addendum is not None
    assert result.addendum.affected_package_types == []
    assert result.addendum.affected_evidence is None
    reasons = {(i.field, i.reason) for i in result.issues}
    assert ("affected_package_types", "unknown_package_type") in reasons
    assert ("changes", "missing") in reasons  # no table: R7 treats relevance as unclear


def test_an_undated_addendum_says_so() -> None:
    result = _read(text_pdf(["ADDENDUM NO. 6", "Applies to: SWGR-A (switchgear)"]))
    assert result.addendum is not None
    assert result.addendum.issue_date is None
    assert result.addendum.affected_package_types == [PackageType.SWITCHGEAR]
    assert ("issue_date", "missing") in {(i.field, i.reason) for i in result.issues}


def test_a_document_that_only_mentions_addenda_is_not_one() -> None:
    result = _read(text_pdf(["Please acknowledge all addenda with your bid."]))
    assert result.addendum is None
