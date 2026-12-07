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
from releasegate_core.enums import ExtractionMethod, PackageType
from releasegate_core.evidence import Evidence
from releasegate_core.records import ExtractionIssue, Grounded
from releasegate_core.units import NUMBER_PATTERN
from releasegate_docai.extract.labels import Located
from releasegate_docai.extract.reader import FieldReader, located
from releasegate_docai.table_headers import TableKind
from releasegate_docai.table_pairs import AttributePair, LabelPair, attribute_pairs
from releasegate_docai.tables import Table

_KIND_MARKERS: dict[ValueKind, re.Pattern[str]] = {
    ValueKind.BREAKER_FRAME: re.compile(r"(?i:\d\s*AF\b|frame)"),
    ValueKind.BREAKER_TRIP: re.compile(r"(?i:\d\s*AT\b|trip|sensor|plug)"),
}
"""How to tell which of several attributes a label names, from the printed value."""


def _split_shared(pair: AttributePair, catalog: AttributeCatalog) -> dict[str, str] | None:
    """Assign the parts of a value printed under a shared label (``Main circuit breaker:
    3000AF / 2500AT``) to the attributes they name, or ``None`` when that is not clear."""
    return _split_value(pair.keys, pair.pair.value.text, catalog)


def _split_value(
    keys: Sequence[str], text: str, catalog: AttributeCatalog
) -> dict[str, str] | None:
    parts = [p.strip() for p in text.split("/") if p.strip()]
    assigned: dict[str, str] = {}
    for part in parts:
        owners = [
            key
            for key in keys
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


_ELECTRICAL_RATING = re.compile(
    rf"(?<![\w.,]){NUMBER_PATTERN}\s*(?:"
    r"A|AF|AT|AIC|kA|kAIC|amps?|amperes?|"
    r"V|kV|VAC|VDC|volts?|VA|kVA|MVA|var|kvar|Mvar|W|kW|MW|Hz|ohms?|Ω|SCCR"
    r")\b",
    re.IGNORECASE,
)


def _unknown_label(reader: FieldReader, pair: LabelPair) -> None:
    if _ELECTRICAL_RATING.search(pair.value.text) is None:
        reader.issue("attributes", "unknown_label", pair.label.text)
        return
    table = pair.table
    method = ExtractionMethod.OCR if table.text_source == "ocr" else ExtractionMethod.NATIVE_TEXT
    # Table cells retain the source words and their locations.
    evidence = tuple(
        Evidence(
            doc_id=reader.source.doc_id,
            sha256=reader.source.sha256,
            page=table.page,
            bbox=cell.text_bbox,
            quote=cell.text,
            method=method,
        )
        for cell in (pair.label, pair.value)
    )
    reader.issues.append(
        ExtractionIssue(
            doc_id=reader.doc_id,
            field="attributes.unmapped_rating",
            reason="unknown_label",
            detail=f"{pair.label.text}: {pair.value.text}",
            page=table.page,
            evidence=evidence,
        )
    )


def read_attributes(reader: FieldReader, catalog: AttributeCatalog) -> dict[str, Grounded[str]]:
    printed: dict[str, list[tuple[str, Located]]] = {}
    for pair in attribute_pairs(reader.text.tables, catalog):
        where = located(pair.pair.table, pair.pair.value)
        if not pair.keys:
            if pair.pair.table.kind is TableKind.ATTRIBUTES:
                _unknown_label(reader, pair.pair)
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
    for keys, label, value, where in _ocr_rows(reader, catalog):
        if any(key in printed for key in keys):
            continue
        if len(keys) == 1:
            printed[keys[0]] = [(value, where)]
            continue
        split = _split_value(keys, value, catalog)
        if split is None:
            reader.issue("attributes", "ambiguous_label", f"{label!r} could name {', '.join(keys)}")
            continue
        for key, part in split.items():
            printed[key] = [(part, where)]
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


_MAX_LABEL_WORDS = 6


def _ocr_rows(
    reader: FieldReader, catalog: AttributeCatalog
) -> list[tuple[tuple[str, ...], str, str, Located]]:
    """Label and value rows read from recognized lines, for attributes no table gave.

    A scanned or faxed form often comes back from OCR as plain lines, one per table row
    (``Enclosure type Level 2 sound attenuated walk-in enclosure``), with no table found.
    A line counts only when it starts with a catalog label, longest label first, and
    something follows it. Only OCR pages are read this way: a text layer keeps its tables,
    and its prose is never taken for a row.
    """
    ocr = {page.number for page in reader.text.pages if page.source == "ocr"}
    rows: list[tuple[tuple[str, ...], str, str, Located]] = []
    for line in reader.text.lines:
        if line.page not in ocr:
            continue
        parts = line.text.split()
        for cut in range(min(len(parts) - 1, _MAX_LABEL_WORDS), 0, -1):
            label = " ".join(parts[:cut]).rstrip(":")
            specs = catalog.match_label(label)
            if not specs:
                continue
            value = " ".join(parts[cut:]).lstrip(":").strip()
            if value:
                rows.append((tuple(spec.key for spec in specs), label, value, line.located))
            break
    return rows


__all__ = ["choose_catalog", "read_attributes"]
