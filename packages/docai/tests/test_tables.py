"""Tables on the synthetic POs and submittals of both layouts, with cell boxes."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pytest

from releasegate_docai.table_headers import ColumnRole, TableKind, column_role, is_header_row
from releasegate_docai.tables import Table, extract_tables

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC = ROOT / "data" / "synthetic"
TOLERANCE = 1.0

LAYOUT_A_POS = sorted((SYNTHETIC / "ALPHA").glob("*/PO-*_rev*.pdf"))
LAYOUT_B_POS = sorted((SYNTHETIC / "BETA").glob("*/PO-*_rev*.pdf"))
SUBMITTALS = sorted(
    p
    for project in ("ALPHA", "BETA")
    for p in (SYNTHETIC / project).glob("*/26*_Rev*.pdf")
    if "scanned" not in p.name and "comments" not in p.name
)


@cache
def tables_of(path: Path) -> list[Table]:
    return extract_tables(path.read_bytes())


def test_fixture_sets_cover_both_layouts() -> None:
    assert len(LAYOUT_A_POS) >= 6
    assert len(LAYOUT_B_POS) >= 6
    assert len(SUBMITTALS) >= 8


@pytest.mark.parametrize("path", LAYOUT_A_POS + LAYOUT_B_POS, ids=lambda p: p.name)
def test_po_line_and_attribute_tables_are_recovered(path: Path) -> None:
    kinds = {table.kind for table in tables_of(path)}
    assert TableKind.PO_LINES in kinds
    assert kinds & {TableKind.ATTRIBUTES, TableKind.KEY_VALUE}


@pytest.mark.parametrize("path", LAYOUT_A_POS, ids=lambda p: p.name)
def test_layout_a_revision_history_is_a_table(path: Path) -> None:
    revisions = [t for t in tables_of(path) if t.kind is TableKind.REVISIONS]
    assert revisions
    table = revisions[0]
    assert table.column_of(ColumnRole.REVISION) is not None
    assert table.column_of(ColumnRole.DATE) is not None


@pytest.mark.parametrize("path", LAYOUT_A_POS + LAYOUT_B_POS + SUBMITTALS, ids=lambda p: p.name)
def test_every_cell_box_holds_its_words(path: Path) -> None:
    for table in tables_of(path):
        x0, y0, x1, y1 = table.bbox
        for cell in table.cells:
            assert cell.text == " ".join(w.text for w in cell.words)
            cx0, cy0, cx1, cy1 = cell.bbox
            assert x0 - TOLERANCE <= cx0
            assert cx1 <= x1 + TOLERANCE
            assert y0 - TOLERANCE <= cy0
            assert cy1 <= y1 + TOLERANCE
            for word in cell.words:
                wx = (word.bbox[0] + word.bbox[2]) / 2
                wy = (word.bbox[1] + word.bbox[3]) / 2
                assert cx0 - TOLERANCE <= wx <= cx1 + TOLERANCE
                assert cy0 - TOLERANCE <= wy <= cy1 + TOLERANCE


def test_po_line_cells_read_as_printed() -> None:
    path = SYNTHETIC / "ALPHA" / "SWGR-A" / "PO-ALPHA-1001_rev3.pdf"
    lines = next(t for t in tables_of(path) if t.kind is TableKind.PO_LINES)
    amount = lines.column_of(ColumnRole.AMOUNT)
    assert amount is not None
    first = lines.body()[0]
    cell = first[amount]
    assert cell is not None
    assert cell.text == "USD 1,250,000.00"
    evidence = lines.evidence(cell, doc_id="po", sha256="0" * 64)
    assert evidence.quote == "USD 1,250,000.00"
    assert evidence.page == lines.page
    assert evidence.bbox is not None


@pytest.mark.parametrize(
    ("heading", "role"),
    [
        ("Unit price", ColumnRole.UNIT_PRICE),
        ("Qty", ColumnRole.QUANTITY),
        ("Extended", ColumnRole.AMOUNT),
        ("Rev", ColumnRole.REVISION),
        ("Attribute", ColumnRole.ATTRIBUTE),
        ("Requirement", ColumnRole.VALUE),
        ("Colour of the moon", None),
    ],
)
def test_headings_normalize_to_roles(heading: str, role: ColumnRole | None) -> None:
    assert column_role(heading) == role


def test_header_row_needs_headings_not_values() -> None:
    assert is_header_row(["Line", "Description", "Qty", "Unit price"])
    assert not is_header_row(["1", "480 V switchgear", "1", "USD 1,250,000.00"])
