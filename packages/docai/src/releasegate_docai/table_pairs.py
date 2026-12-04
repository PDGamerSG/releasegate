"""Label and value pairs from tables, with attribute labels mapped to the catalog.

Two table shapes carry labelled values:

* attribute tables, with an "Attribute" column and a value column ("Requirement",
  "Offered", "Value");
* key-value tables, with no header row and label/value columns side by side, as in a PO
  header block (``PO Number | PO-ALPHA-1001 | Revision | 3``).

:func:`label_pairs` reads both into :class:`LabelPair` objects that keep the cells, so a
value is cited by the exact words of its cell. :func:`attribute_pairs` maps each label to
release-critical catalog attributes through the catalog's synonyms. A label shared by
attributes of different kinds ("main breaker": frame and trip) maps to all of them; the
extractor decides by reading the value. An unknown label maps to nothing and is reported,
never guessed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from releasegate_core.catalog import AttributeCatalog
from releasegate_docai.table_headers import VALUE_ROLES, ColumnRole, TableKind
from releasegate_docai.tables import Table, TableCell


@dataclass(frozen=True, slots=True)
class LabelPair:
    label: TableCell
    value: TableCell
    table: Table


@dataclass(frozen=True, slots=True)
class AttributePair:
    keys: tuple[str, ...]
    """Catalog attribute keys the label may name; empty when the label is unknown."""
    pair: LabelPair


def _attribute_columns(table: Table) -> tuple[int, int] | None:
    label = table.column_of(ColumnRole.ATTRIBUTE)
    if label is None:
        return None
    for role in VALUE_ROLES:
        value = table.column_of(role)
        if value is not None:
            return label, value
    return None


def label_pairs(tables: Sequence[Table]) -> list[LabelPair]:
    """Every non-empty label with a non-empty value, in page and row order."""
    pairs: list[LabelPair] = []
    for table in tables:
        if table.kind is TableKind.ATTRIBUTES:
            columns = _attribute_columns(table)
            spans = [columns] if columns is not None else []
        elif table.kind is TableKind.KEY_VALUE:
            spans = [(c, c + 1) for c in range(0, table.n_columns - 1, 2)]
        else:
            continue
        for row in table.body():
            for label_col, value_col in spans:
                label, value = row[label_col], row[value_col]
                if label is not None and value is not None and label.text and value.text:
                    pairs.append(LabelPair(label=label, value=value, table=table))
    return pairs


def attribute_pairs(tables: Sequence[Table], catalog: AttributeCatalog) -> list[AttributePair]:
    """Label pairs with the catalog keys each label names."""
    found: list[AttributePair] = []
    for pair in label_pairs(tables):
        label = pair.label.text.rstrip(":").strip()
        keys = tuple(spec.key for spec in catalog.match_label(label))
        found.append(AttributePair(keys=keys, pair=pair))
    return found
