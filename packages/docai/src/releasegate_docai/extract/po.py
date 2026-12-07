"""Purchase order extraction: one :class:`PoRevision` per PO document.

Fields are found by the labels buyers print (``PO Number``, ``Order No.``, ``Amendment
No.``, ``Status``, ``Seller``), never by position on one known form, and every value goes
through the grounding guard before it is kept. A value that is missing, unreadable or
printed two different ways is left empty with an issue: rules read that as missing
evidence (AGENTS.md, principles 2 and 4).

Execution and status are read from every signal the document prints and must agree:

* ``executed`` is ``True`` for an explicit execution status or evidence of both parties'
  signatures. Explicitly unsigned or pending execution is ``False``. Contradictory
  execution signals leave it ``None``.
* ``status`` comes from the status field, the revision history row of this revision and
  any hold or cancellation notice. Disagreement leaves it ``None``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from releasegate_core.catalog import AttributeCatalog, load_catalog
from releasegate_core.enums import PackageType
from releasegate_core.records import ExtractionIssue, Grounded, PoLine, PoRevision, PoStatus
from releasegate_docai.dates import find_dates
from releasegate_docai.extract.attributes import choose_catalog, read_attributes
from releasegate_docai.extract.fallback import (
    ExtractionFallback,
    explicit_date,
    identifier,
    label_of,
    labelled_value,
    missing_fields,
)
from releasegate_docai.extract.labels import Located, normalize_label
from releasegate_docai.extract.reader import FieldReader, Signal, inside_any, located
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.pages import Page, read_pdf
from releasegate_docai.table_headers import ColumnRole, TableKind
from releasegate_docai.tables import Table, extract_tables, page_tables

PO_NUMBER_LABELS = (
    "PO Number",
    "PO No",
    "PO #",
    "Purchase Order",
    "Purchase Order Number",
    "Purchase Order No",
    "Order Number",
    "Order No",
)
REVISION_LABELS = (
    "Revision",
    "Rev",
    "Revision No",
    "Rev No",
    "Amendment",
    "Amendment No",
    "Amendment Number",
    "Change Order No",
)
DATE_LABELS = (
    "Date issued",
    "Issue date",
    "Date of issue",
    "PO date",
    "Order date",
    "Revision date",
    "Amendment date",
    "Dated",
    "Date",
)
EFFECTIVE_DATE_LABELS = ("Effective date", "Date effective")
STATUS_LABELS = ("Status", "PO status", "Order status")
SUPPLIER_LABELS = ("Vendor", "Seller", "Supplier", "Vendor name", "Supplier name", "Manufacturer")
PACKAGE_LABELS = ("Package", "Equipment", "Package tag", "Equipment tag")
TOTAL_LABELS = (
    "Order total",
    "Total order value",
    "PO total",
    "Total value",
    "Grand total",
    "Total",
)
OTHER_LABELS = (
    "Buyer contact",
    "Buyer",
    "Site",
    "Project",
    "Required on site",
    "Delivery required by",
    "Seller's representative",
    "Buyer's representative",
    "Title",
    "By",
)
KNOWN_LABELS = (
    *PO_NUMBER_LABELS,
    *REVISION_LABELS,
    *EFFECTIVE_DATE_LABELS,
    *DATE_LABELS,
    *STATUS_LABELS,
    *SUPPLIER_LABELS,
    *PACKAGE_LABELS,
    *TOTAL_LABELS,
    *OTHER_LABELS,
)

_LABEL = r"(?i:{})"
_INLINE_PO = re.compile(
    _LABEL.format(r"\b(?:P\.?\s?O\.?|purchase\s+order|order)\s*(?:number|no\.?|#)\s*:?")
    + r"\s*(?P<value>[A-Z0-9][A-Z0-9/-]*\d[A-Z0-9/-]*)"
)
_INLINE_REVISION = re.compile(
    _LABEL.format(r"\b(?:revision|rev\.?|amendment)\s*(?:number|no\.?|#)?\s*:?")
    + r"\s*(?P<value>\d{1,3}|[A-Z])\b(?![\w-])"
)
_INLINE_DATED = re.compile(
    _LABEL.format(r"\b(?:dated|date issued|issue date|revision date|amendment date)\s*:?")
    + r"\s*(?P<value>.+)"
)
_INLINE_EFFECTIVE = re.compile(
    _LABEL.format(r"^(?:effective date|date effective)\s*:?") + r"\s*(?P<value>.+)"
)
_INLINE_STATUS = re.compile(
    _LABEL.format(r"^(?:po\s+|order\s+)?status\s*:")
    + r"\s*(?P<value>[A-Za-z][A-Za-z ]*?)[\s.,;:]*$"
)
_SUPERSEDES = re.compile(
    _LABEL.format(r"\bsupersed(?:es|ing)\s+(?:revision|rev\.?|amendment)(?:\s*no\.?)?\s*")
    + r"(?P<value>\d{1,3}|[A-Z])\b"
)
_REFERS_BACK = re.compile(r"(?i:\b(?:supersed(?:es|ing)|replac(?:es|ing)|cancels)\s*)$")
_HISTORY_LINE = re.compile(
    _LABEL.format(r"^(?:revision|rev\.?|amendment)") + r"\s+(?P<rev>\d{1,3}|[A-Z])\s+(?P<rest>.+)$"
)
_TAG = re.compile(r"^(?P<value>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b")
_AMOUNT = re.compile(
    r"(?P<printed>(?P<currency>USD|EUR|INR|GBP|[$€₹£])?\s*(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?))"
)
_CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "₹": "INR", "£": "GBP"}

_STATUS_WORDS: dict[str, tuple[PoStatus, bool | None]] = {
    "executed": (PoStatus.ACTIVE, True),
    "signed": (PoStatus.ACTIVE, True),
    "fully executed": (PoStatus.ACTIVE, True),
    "signed by both parties": (PoStatus.ACTIVE, True),
    "countersigned": (PoStatus.ACTIVE, True),
    "issued": (PoStatus.ACTIVE, None),
    "active": (PoStatus.ACTIVE, None),
    "open": (PoStatus.ACTIVE, None),
    "released": (PoStatus.ACTIVE, None),
    "issued unsigned": (PoStatus.ACTIVE, False),
    "unsigned": (PoStatus.ACTIVE, False),
    "draft": (PoStatus.ACTIVE, False),
    "not executed": (PoStatus.ACTIVE, False),
    "not fully executed": (PoStatus.ACTIVE, False),
    "on hold": (PoStatus.ON_HOLD, None),
    "hold": (PoStatus.ON_HOLD, None),
    "suspended": (PoStatus.ON_HOLD, None),
    "cancelled": (PoStatus.CANCELLED, None),
    "canceled": (PoStatus.CANCELLED, None),
    "void": (PoStatus.CANCELLED, None),
    "voided": (PoStatus.CANCELLED, None),
}
"""Status words: the commercial state they print and what they say about execution."""

_HISTORY_STATUS = re.compile(
    r"(?<!\S)(?P<value>"
    + "|".join(map(re.escape, sorted(_STATUS_WORDS, key=len, reverse=True)))
    + r")[\s.,;:]*$",
    re.IGNORECASE,
)

_NOTICES = re.compile(
    r"^(?P<value>NOTICE OF HOLD|ON HOLD|NOTICE OF CANCELLATION|CANCELLED|CANCELED|VOID)\b"
)
_NOTICE_STATUS = {
    "NOTICE OF HOLD": PoStatus.ON_HOLD,
    "ON HOLD": PoStatus.ON_HOLD,
    "NOTICE OF CANCELLATION": PoStatus.CANCELLED,
    "CANCELLED": PoStatus.CANCELLED,
    "CANCELED": PoStatus.CANCELLED,
    "VOID": PoStatus.CANCELLED,
}
_UNSIGNED = re.compile(r"\b(?:not signed|not executed|unsigned|draft)\b", re.IGNORECASE)
_SIGNATURE = re.compile(r"/s/\s*[A-Z][\w.'-]*(?:\s+[A-Z][\w.'-]*)+", re.IGNORECASE)
_PARTY_SIGNATURE = re.compile(
    r"^(?:(?:awaiting|pending)\s+(?:the\s+)?)?"
    r"(?P<party>buyer|purchaser|supplier|seller|vendor)(?:['\u2019]s)?\s+"
    r"(?:(?:counter[ -]?)?signature|(?:not\s+)?signed)\b",
    re.IGNORECASE,
)
_PENDING_SIGNATURE = re.compile(
    r"\b(?:awaiting|pending)\b.*\b(?:counter[ -]?)?signatures?\b"
    r"|\b(?:counter[ -]?)?signatures?\s*:?\s*(?:is\s+)?(?:pending|awaited)\b",
    re.IGNORECASE,
)


@dataclass(slots=True)
class PoExtraction:
    """The record read from one PO document, or ``None`` when its number or revision
    could not be read, with every issue met and the grounding counts."""

    record: PoRevision | None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)
    package_type: PackageType | None = None


def normalize_revision(text: str) -> str:
    """``"00"`` and ``"0"`` are revision 0; letters are kept in upper case."""
    value = text.strip()
    return str(int(value)) if value.isdigit() else value.upper()


def written_revision(text: str) -> str | None:
    return normalize_revision(text) if re.fullmatch(r"[0-9]{1,3}|[A-Za-z]", text) else None


_IDENTITY_FIELDS = {
    "po_number": "Current purchase order number; copy the identifier only",
    "revision": "Current purchase order revision; copy only the revision letter or number",
}
_MODEL_STATUS_LABELS = {*map(normalize_label, STATUS_LABELS), "commercial state", "order state"}
_MODEL_EXECUTION_LABELS = _MODEL_STATUS_LABELS | {
    "execution",
    "signature status",
    "execution status",
}
_MODEL_TOTAL_LABELS = {*map(normalize_label, TOTAL_LABELS), "contract sum", "order amount"}


def _fallback_status(text: str) -> PoStatus | None:
    if label_of(text) not in _MODEL_STATUS_LABELS:
        return None
    status = _STATUS_WORDS.get(normalize_label(labelled_value(text)))
    return status[0] if status is not None else None


def _fallback_execution(text: str) -> bool | None:
    if label_of(text) not in _MODEL_EXECUTION_LABELS:
        return None
    wording = normalize_label(labelled_value(text))
    status = _STATUS_WORDS.get(wording)
    return status[1] if status is not None else None


def _fallback_total(text: str) -> tuple[Decimal, str] | None:
    if label_of(text) not in _MODEL_TOTAL_LABELS:
        return None
    match = _AMOUNT.fullmatch(labelled_value(text))
    if match is None or not (currency := match.group("currency")):
        return None
    return Decimal(match.group("number").replace(",", "")), _CURRENCY_SYMBOLS.get(
        currency, currency
    )


def _recover_fields(
    fallback: ExtractionFallback,
    reader: FieldReader,
    record: PoRevision,
    catalog: AttributeCatalog | None,
) -> PoRevision:
    header = missing_fields(
        {
            "revision_date": "Issue date of the current revision; copy only the date",
            "status": "Current commercial status of this order; copy the full labelled line",
            "executed": "Explicit execution status of this order; copy the full labelled line",
            "package_tag": "Equipment package tag for this order; copy the identifier only",
            "total_value": "Total value of the current order with currency; copy the full line",
        },
        dict(record),
        reader.issues,
    )
    contested = {i.field for i in reader.issues}
    attributes = {
        a.key: f"{a.label} of the ordered equipment; copy the exact value including units"
        for a in (catalog.critical() if catalog else [])
        if a.key not in record.attributes and f"attributes.{a.key}" not in contested
    }
    values = fallback.read(
        reader.source,
        reader.issues,
        reader.report,
        "purchase order",
        header | attributes,
        known={"po_number": record.po_number.value, "revision": record.revision.value},
    )
    total = record.total_value
    if total is None and (amount := values.get("total_value", _fallback_total, full_line=True)):
        total = Grounded[Decimal](
            value=amount.value[0],
            unit=amount.value[1],
            confidence=amount.confidence,
            evidence=amount.evidence,
        )
    return record.model_copy(
        update={
            "revision_date": record.revision_date or values.get("revision_date", explicit_date),
            "status": record.status or values.get("status", _fallback_status, full_line=True),
            "executed": record.executed
            or values.get("executed", _fallback_execution, full_line=True),
            "package_tag": record.package_tag or values.get("package_tag", identifier),
            "total_value": total,
            "attributes": record.attributes
            | {
                key: value
                for key in attributes
                if (value := values.get(key, str, field=f"attributes.{key}")) is not None
            },
        }
    )


def _po_numbers(reader: FieldReader) -> list[Signal[str]]:
    signals: list[Signal[str]] = []
    for value in reader.text.cell_values(PO_NUMBER_LABELS):
        token = value.text.split()[0] if value.text.split() else ""
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9/-]*\d[A-Za-z0-9/-]*", token):
            signals.append(Signal(token, token, value))
    for match, line in reader.text.line_matches(_INLINE_PO):
        printed = match.group("value")
        signals.append(Signal(printed, printed, line.located))
    return signals


def _revisions(reader: FieldReader) -> list[Signal[str]]:
    signals: list[Signal[str]] = []
    for value in reader.text.cell_values(REVISION_LABELS):
        printed = value.text.strip()
        if re.fullmatch(r"\d{1,3}|[A-Za-z]", printed):
            signals.append(Signal(normalize_revision(printed), printed, value))
    for match, line in reader.text.line_matches(_INLINE_REVISION):
        if _HISTORY_LINE.match(line.text) and not line.text.lower().startswith("revision "):
            continue
        if _REFERS_BACK.search(line.text[: match.start()]):
            continue  # "Supersedes revision 1" names an earlier revision, not this one
        printed = match.group("value")
        signals.append(Signal(normalize_revision(printed), printed, line.located))
    return signals


def _date_values(
    reader: FieldReader, labels: tuple[str, ...], inline: re.Pattern[str]
) -> list[Located]:
    return reader.text.cell_values(labels) + [
        Located(m["value"], line.page, line.located.bbox)
        for m, line in reader.text.line_matches(inline)
    ]


def _revision_date(reader: FieldReader) -> Grounded[date] | None:
    effective = _date_values(reader, EFFECTIVE_DATE_LABELS, _INLINE_EFFECTIVE)
    values = effective or _date_values(reader, DATE_LABELS, _INLINE_DATED)
    signals: list[Signal[date | str]] = []
    for where in values:
        dates = find_dates(where.text)
        if dates:
            printed, day = dates[0]
            signals.append(Signal(day, printed, where))
        elif effective:
            signals.append(Signal("not a date", where.text, where))
    signals = reader.legible(signals)
    date_signals: list[Signal[date]] = []
    for signal in signals:
        if isinstance(signal.value, date):
            date_signals.append(Signal(signal.value, signal.printed, signal.where))
        else:
            observation = reader.keep(signal.printed, signal.printed, signal.where, "revision_date")
            if observation is not None:
                reader.issues.append(
                    ExtractionIssue(
                        doc_id=reader.doc_id,
                        field="revision_date",
                        reason="ambiguous"
                        if signal.value.startswith("ambiguous:")
                        else "unreadable",
                        detail=f"{observation.value}: {signal.value}",
                        page=observation.evidence.page,
                        evidence=(observation.evidence,),
                    )
                )
            # The labelled date is present. A fallback must preserve the issue.
            return None
    if not date_signals:
        reader.issue("revision_date", "missing")
        return None
    first = date_signals[0]
    return reader.keep(first.value, first.printed, first.where, "revision_date")


def _history_rows(
    reader: FieldReader, revision: str
) -> list[tuple[Located | None, Located | None]]:
    """The description and status of this revision, each at its printed location."""
    rows: list[tuple[Located | None, Located | None]] = []
    for table in reader.text.tables:
        rev_col = next(
            (c.index for c in table.columns if c.role and c.role.value == "revision"), None
        )
        if rev_col is None or table.header_rows == 0:
            continue
        desc_col = next(
            (c.index for c in table.columns if c.role and c.role.value == "description"), None
        )
        status_col = next(
            (c.index for c in table.columns if c.role and c.role.value == "status"), None
        )
        for row in table.body():
            rev = row[rev_col]
            if rev is None or not rev.text or normalize_revision(rev.text) != revision:
                continue
            desc = row[desc_col] if desc_col is not None else None
            status = row[status_col] if status_col is not None else None
            rows.append(
                (located(table, desc) if desc else None, located(table, status) if status else None)
            )
    for line in reader.text.lines:
        match = _HISTORY_LINE.match(line.text)
        if match is None or normalize_revision(match.group("rev")) != revision:
            continue
        rest = match.group("rest")
        dates = find_dates(rest)
        if not dates or not rest.startswith(dates[0][0]):
            continue
        body = rest[len(dates[0][0]) :].strip(" ,")
        status_match = _HISTORY_STATUS.search(body)
        description = body[: status_match.start()].strip() if status_match else body
        # With terminal punctuation, separate the status from a sentence ending in
        # a status word, such as "Once this amendment is executed."
        if (
            status_match
            and body[status_match.end("value") :].strip()
            and description
            and not description.endswith(("-", "\N{EN DASH}", "—", "|", ":", ";"))
        ):
            status_match = None
            description = body
        where = line.located
        rows.append(
            (
                Located(description, where.page, where.bbox) if description else None,
                Located(status_match["value"], where.page, where.bbox) if status_match else None,
            )
        )
    return rows


def _status_and_execution(
    reader: FieldReader, history: list[tuple[Located | None, Located | None]]
) -> tuple[Grounded[PoStatus] | None, dict[str, Grounded[bool] | None]]:
    statuses: list[Signal[PoStatus]] = []
    executions: list[Signal[bool]] = []
    buyer_signatures: list[Signal[bool]] = []
    supplier_signatures: list[Signal[bool]] = []

    def word_signal(printed: str, where: Located) -> None:
        meaning = _STATUS_WORDS.get(normalize_label(printed))
        if meaning is None:
            return
        state, executed = meaning
        statuses.append(Signal(state, printed, where))
        if executed is not None:
            executions.append(Signal(executed, printed, where))

    for value in reader.text.cell_values(STATUS_LABELS):
        word_signal(value.text.strip(), value)
    for match, line in reader.text.line_matches(_INLINE_STATUS):
        word_signal(match.group("value"), line.located)
    for _, status_word in history:
        if status_word:
            word_signal(status_word.text, status_word)
    history_regions = [
        (table.page, table.bbox)
        for table in reader.text.tables
        if table.kind is TableKind.REVISIONS
    ]
    for line in reader.text.lines:
        # Rows of earlier revisions ("2 ... Issued unsigned") describe other documents.
        if _HISTORY_LINE.match(line.text) or inside_any(line.located, history_regions):
            continue
        if match := _NOTICES.match(line.text):
            printed = match.group("value")
            statuses.append(Signal(_NOTICE_STATUS[printed], printed, line.located))
        unsigned = bool(_UNSIGNED.search(line.text) or _PENDING_SIGNATURE.search(line.text))
        if unsigned:
            executions.append(Signal(False, line.text, line.located))
        party = _PARTY_SIGNATURE.match(line.text)
        if party and (unsigned or _SIGNATURE.search(line.text)):
            signals = (
                buyer_signatures
                if party["party"].lower() in {"buyer", "purchaser"}
                else supplier_signatures
            )
            signals.append(Signal(not unsigned, line.text, line.located))

    buyer = reader.agreed("buyer_signature", buyer_signatures) if buyer_signatures else None
    supplier = (
        reader.agreed("supplier_signature", supplier_signatures) if supplier_signatures else None
    )
    bilateral = (
        min((buyer, supplier), key=lambda signature: signature.confidence)
        if buyer and buyer.value and supplier and supplier.value
        else None
    )
    # Check explicit statuses and the pair of signatures against any negative evidence.
    if bilateral and any(not s.value for s in executions):
        signal = buyer_signatures[0]
        executions.append(signal)
    executed = reader.agreed("executed", executions) if executions or not bilateral else bilateral

    status = reader.agreed("status", statuses)
    return status, {"executed": executed, "buyer_signature": buyer, "supplier_signature": supplier}


def _first_cell(
    reader: FieldReader, name: str, values: list[Located], parse: re.Pattern[str]
) -> Grounded[str] | None:
    for value in values:
        if match := parse.match(value.text.strip()):
            printed = match.group("value")
            return reader.keep(printed, printed, value, name)
    reader.issue(name, "missing")
    return None


def _total(reader: FieldReader) -> Grounded[Decimal] | None:
    for value in reader.text.cell_values(TOTAL_LABELS):
        match = _AMOUNT.search(value.text)
        if match is None:
            continue
        try:
            amount = Decimal(match.group("number").replace(",", ""))
        except InvalidOperation:
            continue
        currency = match.group("currency")
        unit = _CURRENCY_SYMBOLS.get(currency or "", currency)
        return reader.keep(amount, match.group("printed").strip(), value, "total_value", unit=unit)
    reader.issue("total_value", "missing")
    return None


def _supersedes(reader: FieldReader) -> Grounded[str] | None:
    for match, line in reader.text.line_matches(_SUPERSEDES):
        printed = match.group("value")
        return reader.keep(normalize_revision(printed), printed, line.located, "supersedes")
    return None


_QUANTITY = re.compile(r"^(?P<value>\d+(?:\.\d+)?)(?:\s+(?P<unit>[A-Za-z]{1,6}))?$")


def _lines(reader: FieldReader) -> list[PoLine]:
    """Numbered rows of the line item tables; total and subtotal rows have no number."""
    lines: list[PoLine] = []
    for table in reader.text.tables:
        if table.kind is not TableKind.PO_LINES:
            continue
        number_col = table.column_of(ColumnRole.LINE)
        desc_col = table.column_of(ColumnRole.DESCRIPTION)
        qty_col = table.column_of(ColumnRole.QUANTITY)
        unit_col = table.column_of(ColumnRole.UNIT)
        if number_col is None:
            continue
        for row in table.body():
            number_cell = row[number_col]
            if number_cell is None or not re.fullmatch(r"\d{1,4}", number_cell.text):
                continue
            number = int(number_cell.text)
            name = f"lines[{number}]"
            desc = row[desc_col] if desc_col is not None else None
            qty = row[qty_col] if qty_col is not None else None
            unit_cell = row[unit_col] if unit_col is not None else None
            description = (
                reader.keep(desc.text, desc.text, located(table, desc), f"{name}.description")
                if desc is not None and desc.text
                else None
            )
            quantity = None
            if qty is not None and (match := _QUANTITY.match(qty.text.strip())):
                unit = match.group("unit") or (
                    unit_cell.text if unit_cell and unit_cell.text else None
                )
                quantity = reader.keep(
                    match.group("value"),
                    qty.text.strip(),
                    located(table, qty),
                    f"{name}.quantity",
                    unit=unit,
                )
            lines.append(PoLine(line_number=number, description=description, quantity=quantity))
    return lines


def extract_purchase_order(
    pages: Sequence[Page],
    *,
    doc_id: str,
    sha256: str,
    tables: Sequence[Table] | None = None,
    package_type: PackageType | None = None,
    fallback: ExtractionFallback | None = None,
) -> PoExtraction:
    """Read one PO revision from its pages (native text or OCR words).

    ``package_type`` picks the attribute catalog. Without it, the catalog whose labels
    the document matches best is used; when none matches clearly, attributes are left
    empty with an issue.
    """
    found_tables = list(tables) if tables is not None else _tables_of(pages)
    reader = FieldReader(pages, found_tables, doc_id, sha256, KNOWN_LABELS)
    po_number = reader.agreed("po_number", _po_numbers(reader))
    revision = reader.agreed("revision", _revisions(reader))
    if fallback is not None and (po_number is None or revision is None):
        values = fallback.read(
            reader.source,
            reader.issues,
            reader.report,
            "purchase order",
            missing_fields(
                _IDENTITY_FIELDS, {"po_number": po_number, "revision": revision}, reader.issues
            ),
        )
        po_number = po_number or values.get("po_number", identifier)
        revision = revision or values.get("revision", written_revision)
    if po_number is None or revision is None:
        return PoExtraction(record=None, issues=reader.issues, report=reader.report)

    context = (
        " ".join(v.text for v in reader.text.cell_values((*PACKAGE_LABELS, "Description")))
        + " "
        + " ".join(
            cell.text
            for table in found_tables
            if table.kind is TableKind.PO_LINES
            and (col := table.column_of(ColumnRole.DESCRIPTION)) is not None
            for row in table.body()
            if (cell := row[col]) is not None
        )
    )
    catalog = load_catalog(package_type) if package_type else choose_catalog(found_tables, context)
    if catalog is None:
        reader.issue("attributes", "no_catalog", "no attribute catalog matches the labels")
    history = _history_rows(reader, revision.value)
    status, execution = _status_and_execution(reader, history)
    summary = next((desc for desc, _ in history if desc and desc.text), None)
    record = PoRevision(
        doc_id=doc_id,
        po_number=po_number,
        revision=revision,
        revision_date=_revision_date(reader),
        executed=execution["executed"],
        buyer_signature=execution["buyer_signature"],
        supplier_signature=execution["supplier_signature"],
        status=status,
        supersedes=_supersedes(reader),
        change_summary=reader.keep(summary.text, summary.text, summary, "change_summary")
        if summary
        else None,
        supplier_name=_first_cell(
            reader,
            "supplier_name",
            reader.text.cell_values(SUPPLIER_LABELS, first_line_only=True),
            re.compile(r"(?P<value>.+)"),
        ),
        package_tag=_first_cell(
            reader, "package_tag", reader.text.cell_values(PACKAGE_LABELS), _TAG
        ),
        total_value=_total(reader),
        lines=_lines(reader),
        attributes=read_attributes(reader, catalog) if catalog is not None else {},
    )
    if fallback is not None:
        record = _recover_fields(fallback, reader, record, catalog)
    return PoExtraction(
        record=record,
        issues=reader.issues,
        report=reader.report,
        package_type=catalog.package_type if catalog is not None else None,
    )


def _tables_of(pages: Sequence[Page]) -> list[Table]:
    return [table for page in pages for table in page_tables(page)]


def read_purchase_order(
    data: bytes,
    *,
    doc_id: str,
    sha256: str,
    package_type: PackageType | None = None,
    fallback: ExtractionFallback | None = None,
) -> PoExtraction:
    """Read a PO from PDF bytes with a text layer."""
    pages = read_pdf(data)
    return extract_purchase_order(
        pages,
        doc_id=doc_id,
        sha256=sha256,
        tables=extract_tables(data, pages),
        package_type=package_type,
        fallback=fallback,
    )


__all__ = [
    "KNOWN_LABELS",
    "PoExtraction",
    "choose_catalog",
    "extract_purchase_order",
    "normalize_revision",
    "read_purchase_order",
]
