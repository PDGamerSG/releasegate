"""Release-critical attributes from attribute and key-value tables.

Labels map to catalog attributes through the catalog's synonyms
(:func:`~releasegate_docai.table_pairs.attribute_pairs`). A label some attributes share
("Main circuit breaker: 3000AF / 2500AT") is split by what each part prints; when that
is unclear the label is reported, never guessed. A key printed twice with different
values is reported and dropped.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from releasegate_core.catalog import AttributeCatalog, ValueKind, available_catalogs, load_catalog
from releasegate_core.enums import PackageType
from releasegate_core.records import Grounded
from releasegate_docai.extract.labels import Located
from releasegate_docai.extract.reader import FieldReader, located
from releasegate_docai.table_headers import TableKind
from releasegate_docai.table_pairs import AttributePair, attribute_pairs
from releasegate_docai.tables import Table

_KIND_MARKERS: dict[ValueKind, re.Pattern[str]] = {
    ValueKind.BREAKER_FRAME: re.compile(r"(?i:\d\s*AF\b|frame)"),
    ValueKind.BREAKER_TRIP: re.compile(r"(?i:\d\s*AT\b|trip|sensor|plug)"),
}
"""How to tell which of several attributes a label names, from the printed value."""


def _split_shared(pair: AttributePair, catalog: AttributeCatalog) -> dict[str, str] | None:
    """Assign the parts of a value printed under a shared label (``Main circuit breaker:
    3000AF / 2500AT``) to the attributes they name, or ``None`` when that is not clear."""
    parts = [p.strip() for p in pair.pair.value.text.split("/") if p.strip()]
    assigned: dict[str, str] = {}
    for part in parts:
        owners = [
            key
            for key in pair.keys
            if (marker := _KIND_MARKERS.get(catalog.get(key).kind)) and marker.search(part)
        ]
        if len(owners) != 1 or owners[0] in assigned:
            return None
        assigned[owners[0]] = part
    return assigned or None


_TYPE_WORDS: dict[PackageType, re.Pattern[str]] = {
    PackageType.SWITCHGEAR: re.compile(r"(?i:\bswitchgear\b)"),
    PackageType.SWITCHBOARD: re.compile(r"(?i:\bswitchboards?\b)"),
    PackageType.TRANSFORMER: re.compile(r"(?i:\btransformers?\b)"),
    PackageType.GENERATOR: re.compile(r"(?i:\bgenerators?\b|\bgenset\b)"),
    PackageType.UPS: re.compile(r"(?i:\bUPS\b|uninterruptible)"),
    PackageType.PDU: re.compile(r"(?i:\bPDUs?\b|power distribution units?)"),
    PackageType.ATS: re.compile(r"(?i:\bATS\b|transfer switch)"),
}
"""Words that name a package type, used only to separate catalogs that share labels."""


def choose_catalog(tables: Sequence[Table], context: str = "") -> AttributeCatalog | None:
    """The catalog whose labels the document's attribute labels match most.

    Switchgear and switchboards share most labels, so a tie between the best catalogs is
    broken by the words of ``context`` (the package and line descriptions). ``None`` when
    no catalog matches, or the tie cannot be broken.
    """
    scores: dict[PackageType, int] = {}
    catalogs = {package_type: load_catalog(package_type) for package_type in available_catalogs()}
    for package_type, catalog in catalogs.items():
        scores[package_type] = sum(1 for pair in attribute_pairs(tables, catalog) if pair.keys)
    best = max(scores.values(), default=0)
    if best == 0:
        return None
    leaders = [t for t, score in scores.items() if score == best]
    if len(leaders) > 1:
        leaders = [t for t in leaders if (words := _TYPE_WORDS.get(t)) and words.search(context)]
    return catalogs[leaders[0]] if len(leaders) == 1 else None


def read_attributes(reader: FieldReader, catalog: AttributeCatalog) -> dict[str, Grounded[str]]:
    printed: dict[str, list[tuple[str, Located]]] = {}
    for pair in attribute_pairs(reader.text.tables, catalog):
        where = located(pair.pair.table, pair.pair.value)
        if not pair.keys:
            if pair.pair.table.kind is TableKind.ATTRIBUTES:
                reader.issue("attributes", "unknown_label", pair.pair.label.text)
            continue
        if len(pair.keys) == 1:
            printed.setdefault(pair.keys[0], []).append((pair.pair.value.text, where))
            continue
        split = _split_shared(pair, catalog)
        if split is None:
            reader.issue(
                "attributes",
                "ambiguous_label",
                f"{pair.pair.label.text!r} could name {', '.join(pair.keys)}",
            )
            continue
        for key, part in split.items():
            printed.setdefault(key, []).append((part, where))
    attributes: dict[str, Grounded[str]] = {}
    for key, found in printed.items():
        if len({text for text, _ in found}) > 1:
            reader.issue(f"attributes.{key}", "conflicting", " | ".join(t for t, _ in found))
            continue
        text, where = found[0]
        kept = reader.keep(text, text, where, f"attributes.{key}")
        if kept is not None:
            attributes[key] = kept
    return attributes


__all__ = ["choose_catalog", "read_attributes"]
