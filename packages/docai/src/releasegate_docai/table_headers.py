"""Header normalization: printed column headings to canonical column roles.

Documents name the same column many ways ("Qty", "Quantity", "Qty ordered"). Extractors
look columns up by role, so they read every layout the same way. A heading that matches no
known wording keeps its printed text and gets no role: it is reported, never guessed.

The vocabulary covers PO line tables, attribute tables (including the PO-versus-submittal
comparison form) and the revision and sheet registers that POs and submittals print. It
holds column headings only, never attribute labels: "Voltage" names an attribute in a row,
not a column, and attribute labels are matched against the catalog instead
(:mod:`releasegate_docai.table_attributes`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import StrEnum

from releasegate_core.catalog import normalize_label


class ColumnRole(StrEnum):
    """What a table column holds, whatever its heading says."""

    LINE = "line"
    DESCRIPTION = "description"
    QUANTITY = "quantity"
    UNIT = "unit"
    UNIT_PRICE = "unit_price"
    AMOUNT = "amount"
    ATTRIBUTE = "attribute"
    """The attribute label of an attribute table."""
    VALUE = "value"
    """The attribute value, in a table that prints one value per attribute."""
    PO_VALUE = "po_value"
    """The ordered value, in a table that compares the PO with the submittal."""
    SUBMITTAL_VALUE = "submittal_value"
    """The offered value, in a table that compares the PO with the submittal."""
    REVISION = "revision"
    DATE = "date"
    STATUS = "status"
    SHEET = "sheet"
    TITLE = "title"


VALUE_ROLES = (ColumnRole.VALUE, ColumnRole.PO_VALUE, ColumnRole.SUBMITTAL_VALUE)
"""Columns that hold an attribute's value."""

HEADINGS: dict[ColumnRole, tuple[str, ...]] = {
    ColumnRole.LINE: (
        "line",
        "line no",
        "line number",
        "ln",
        "item",
        "item no",
        "item number",
        "pos",
        "position",
    ),
    ColumnRole.DESCRIPTION: (
        "description",
        "item description",
        "line description",
        "material description",
        "change",
        "change description",
        "description of change",
    ),
    ColumnRole.QUANTITY: ("qty", "quantity", "qty ordered", "quantity ordered", "quan"),
    ColumnRole.UNIT: ("unit", "uom", "unit of measure", "u m"),
    ColumnRole.UNIT_PRICE: ("unit price", "price", "unit cost", "price each", "rate"),
    ColumnRole.AMOUNT: (
        "amount",
        "extended",
        "extended price",
        "extended amount",
        "ext price",
        "extension",
        "line total",
        "total",
        "total price",
    ),
    ColumnRole.ATTRIBUTE: (
        "attribute",
        "parameter",
        "characteristic",
        "rating",
        "property",
        "feature",
    ),
    ColumnRole.VALUE: ("value", "requirement", "data", "rated value"),
    ColumnRole.PO_VALUE: (
        "po value",
        "po requirement",
        "ordered",
        "specified",
        "required",
        "specification",
    ),
    ColumnRole.SUBMITTAL_VALUE: (
        "submittal value",
        "submitted",
        "offered",
        "proposed",
        "provided",
        "vendor value",
    ),
    ColumnRole.REVISION: (
        "rev",
        "revision",
        "rev no",
        "revision no",
        "amendment",
        "amendment no",
    ),
    ColumnRole.DATE: ("date", "issued", "date issued", "issue date", "rev date"),
    ColumnRole.STATUS: ("status",),
    ColumnRole.SHEET: ("sheet", "sheet no", "sheet number", "drawing", "drawing no", "dwg"),
    ColumnRole.TITLE: ("title", "sheet title", "drawing title"),
}


def _index() -> dict[str, ColumnRole]:
    index: dict[str, ColumnRole] = {}
    for role, wordings in HEADINGS.items():
        for wording in wordings:
            key = normalize_label(wording)
            if key in index:
                raise ValueError(f"heading {wording!r} is listed under two roles")
            index[key] = role
    return index


_ROLES = _index()

_DIGIT = re.compile(r"\d")


def column_role(heading: str) -> ColumnRole | None:
    """The role a printed heading names, or ``None`` when the wording is unknown."""
    return _ROLES.get(normalize_label(heading))


def is_header_row(texts: Sequence[str]) -> bool:
    """Whether a table's first row is a row of column headings.

    It is when every non-empty cell is a known heading, or when at least two are and the
    others hold no digit (headings carry words; data rows carry numbers, dates and
    ratings). A label-and-value row such as ``Status | Executed`` is data, because
    ``Executed`` is not a heading.
    """
    filled = [text for text in texts if text.strip()]
    known = [text for text in filled if column_role(text) is not None]
    if not known:
        return False
    if len(known) == len(filled):
        return len(filled) >= 2
    unknown = [text for text in filled if column_role(text) is None]
    return len(known) >= 2 and not any(_DIGIT.search(text) for text in unknown)


class TableKind(StrEnum):
    """What a table is for, decided from its column roles."""

    PO_LINES = "po_lines"
    ATTRIBUTES = "attributes"
    REVISIONS = "revisions"
    SHEET_INDEX = "sheet_index"
    KEY_VALUE = "key_value"
    """No header row and an even number of columns: label and value pairs."""
    OTHER = "other"


def table_kind(roles: Sequence[ColumnRole | None], *, has_header: bool, columns: int) -> TableKind:
    """Classify a table by the roles its headings name."""
    if not has_header:
        return TableKind.KEY_VALUE if columns % 2 == 0 else TableKind.OTHER
    present = set(roles)
    if ColumnRole.ATTRIBUTE in present and present & set(VALUE_ROLES):
        return TableKind.ATTRIBUTES
    if ColumnRole.REVISION in present and present & {ColumnRole.DATE, ColumnRole.DESCRIPTION}:
        return TableKind.REVISIONS
    if ColumnRole.DESCRIPTION in present and present & {
        ColumnRole.QUANTITY,
        ColumnRole.UNIT_PRICE,
        ColumnRole.AMOUNT,
    }:
        return TableKind.PO_LINES
    if {ColumnRole.SHEET, ColumnRole.TITLE} <= present:
        return TableKind.SHEET_INDEX
    return TableKind.OTHER
