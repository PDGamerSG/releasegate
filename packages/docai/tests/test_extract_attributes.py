"""Release-critical attributes mapped from form tables to the catalog."""

from __future__ import annotations

import hashlib

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_docai.extract.attributes import choose_catalog, read_attributes
from releasegate_docai.extract.reader import FieldReader
from releasegate_docai.pages import read_pdf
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
