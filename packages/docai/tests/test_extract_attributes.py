"""Release-critical attributes mapped from form tables to the catalog."""

from __future__ import annotations

import hashlib

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_docai.extract.attributes import choose_catalog, read_attributes
from releasegate_docai.extract.reader import FieldReader
from releasegate_docai.pages import Page, Word, read_pdf
from releasegate_docai.tables import extract_tables

from .conftest import DATA, pairs_pdf


def _reader(data: bytes) -> FieldReader:
    pages = read_pdf(data)
    return FieldReader(
        pages, extract_tables(data, pages), "doc_x", hashlib.sha256(data).hexdigest()
    )


def test_a_shared_label_is_split_by_what_each_part_prints() -> None:
    data = next((DATA / "BETA").glob("*/PO-BETA-2001_rev0.pdf")).read_bytes()
    reader = _reader(data)
    attributes = read_attributes(reader, load_catalog(PackageType.SWITCHBOARD))
    assert attributes["main_breaker_frame"].value == "3000AF"
    assert attributes["main_breaker_trip"].value == "2500AT"
    assert attributes["main_breaker_trip"].evidence.quote == "2500AT"
    assert reader.issues == []


def test_unclear_and_conflicting_attributes_are_reported_not_guessed() -> None:
    rows = [
        ("Voltage", "480Y/277V"),
        ("Main breaker", "3000 A"),
        ("Main bus", "3000 A"),
        ("Main bus ampacity", "3200 A"),
    ]
    data = pairs_pdf(rows)
    reader = _reader(data)
    attributes = read_attributes(reader, load_catalog(PackageType.SWITCHGEAR))
    assert set(attributes) == {"system_voltage"}
    assert {(i.field, i.reason) for i in reader.issues} == {
        ("attributes", "ambiguous_label"),
        ("attributes.main_bus_ampacity", "conflicting"),
    }


def test_catalogs_sharing_labels_are_told_apart_by_the_package_words() -> None:
    data = next((DATA / "BETA").glob("*/PO-BETA-2001_rev0.pdf")).read_bytes()
    tables = extract_tables(data)
    assert choose_catalog(tables) is None
    chosen = choose_catalog(tables, "SWBD-B1: 480 V distribution switchboard")
    assert chosen is not None
    assert chosen.package_type is PackageType.SWITCHBOARD
    assert choose_catalog([]) is None


def _ocr_page(lines: list[str]) -> list[Page]:
    words = [
        Word(
            text=text,
            bbox=(72.0, 100.0 + 14 * i, 420.0, 111.0 + 14 * i),
            block=0,
            line=i,
            confidence=0.93,
        )
        for i, text in enumerate(lines)
    ]
    return [Page(number=1, width=612, height=792, words=words, source="ocr")]


def test_an_ocr_line_that_starts_with_a_catalog_label_gives_its_value() -> None:
    """A fax or scan loses the table: each row comes back as one recognized line."""
    pages = _ocr_page(
        [
            "Power rating 2500 kW",
            "Enclosure type Level 2 sound attenuated walk-in enclosure",
            "Main circuit breaker 4000AF / 4000AT",
            "The enclosure shall be painted on site.",
        ]
    )
    reader = FieldReader(pages, [], "doc_x", "0" * 64)
    attributes = read_attributes(reader, load_catalog(PackageType.GENERATOR))
    assert attributes["kw_rating"].value == "2500 kW"
    assert attributes["enclosure"].value == "Level 2 sound attenuated walk-in enclosure"
    assert attributes["main_breaker_frame"].value == "4000AF"
    assert attributes["main_breaker_trip"].value == "4000AT"
    assert set(attributes) == {"kw_rating", "enclosure", "main_breaker_frame", "main_breaker_trip"}


def test_a_text_layer_line_is_never_read_as_a_table_row() -> None:
    pages = [_ocr_page(["Power rating 2500 kW"])[0].model_copy(update={"source": "text_layer"})]
    reader = FieldReader(pages, [], "doc_x", "0" * 64)
    assert read_attributes(reader, load_catalog(PackageType.GENERATOR)) == {}
