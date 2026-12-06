"""Extract the references, date and disposition printed on native transmittals."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from releasegate_core.enums import Disposition
from releasegate_core.records import ExtractionIssue, Grounded, Transmittal
from releasegate_docai.extract.fallback import (
    ExtractionFallback,
    explicit_date,
    identifier,
    label_of,
    labelled_value,
    missing_fields,
)
from releasegate_docai.extract.labels import Located, normalize_label
from releasegate_docai.extract.po import normalize_revision, written_revision
from releasegate_docai.extract.reader import FieldReader, Signal, date_field, line_signals, located
from releasegate_docai.grounding import GroundingReport
from releasegate_docai.pages import Page, read_pdf
from releasegate_docai.table_headers import ColumnRole
from releasegate_docai.tables import Table, extract_tables

TRANS_NUMBER_LABELS = ("Transmittal No.", "Transmittal number", "Reference", "Ref")
SENDER_LABELS = ("From", "Sender")
RECIPIENT_LABELS = ("To", "Recipient")
_INLINE_TRANS_NUMBER = re.compile(r"(?i)\b(?:ref|transmittal\s+no\.?)\s*:\s*(?P<number>[A-Z0-9-]+)")
_INLINE_DATE = re.compile(r"(?i)\b(?:date|date sent)\s*:\s*(?P<text>.+)")


@dataclass(slots=True)
class TransmittalExtraction:
    """A transmittal record and extraction issues."""

    record: Transmittal | None
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    report: GroundingReport = field(default_factory=GroundingReport)


def _transmittal_item_signals(
    reader: FieldReader,
) -> tuple[list[Signal[str]], list[Signal[str]], list[tuple[str, Located]]]:
    numbers: list[Signal[str]] = []
    revisions: list[Signal[str]] = []
    actions: list[tuple[str, Located]] = []
    for table in reader.text.tables:
        line_col = table.column_of(ColumnRole.LINE)
        rev_col = table.column_of(ColumnRole.REVISION)
        desc_col = table.column_of(ColumnRole.DESCRIPTION)
        reference_col = next(
            (
                column.index
                for column in table.columns
                if normalize_label(column.heading or "") == "reference"
            ),
            None,
        )
        action_col = next(
            (
                column.index
                for column in table.columns
                if normalize_label(column.heading or "") == "action"
            ),
            None,
        )
        if line_col is None or rev_col is None or desc_col is None or reference_col is None:
            continue
        for row in table.body():
            reference = row[reference_col]
            revision = row[rev_col]
            if reference is None or revision is None or not reference.text or not revision.text:
                continue
            numbers.append(
                Signal(reference.text.strip(), reference.text.strip(), located(table, reference))
            )
            revisions.append(
                Signal(
                    normalize_revision(revision.text.strip()),
                    revision.text.strip(),
                    located(table, revision),
                )
            )
            if action_col is not None and (action := row[action_col]) is not None and action.text:
                actions.append((action.text.strip(), located(table, action)))
    inline = re.compile(
        r"(?i)(?P<number>\d{2}\s+\d{2}\s+\d{2}-\d{3})\s+revision\s+"
        r"(?P<revision>[A-Z0-9]{1,3})\b"
    )
    for match, line in reader.text.line_matches(inline):
        numbers.append(Signal(match.group("number"), match.group("number"), line.located))
        revisions.append(
            Signal(
                normalize_revision(match.group("revision")), match.group("revision"), line.located
            )
        )
    action_pattern = re.compile(r"(?i)\baction\s+taken:\s*(?P<value>.+)$")
    for match, line in reader.text.line_matches(action_pattern):
        actions.append((match.group("value").strip(), line.located))
    return numbers, revisions, actions


def extract_transmittal(
    pages: Sequence[Page],
    *,
    doc_id: str,
    sha256: str,
    tables: Sequence[Table] = (),
    fallback: ExtractionFallback | None = None,
) -> TransmittalExtraction:
    reader = FieldReader(
        pages,
        tables,
        doc_id,
        sha256,
        (*TRANS_NUMBER_LABELS, "Date sent", "Date", *SENDER_LABELS, *RECIPIENT_LABELS),
    )
    number_signals: list[Signal[str]] = []
    for value in reader.text.cell_values(TRANS_NUMBER_LABELS):
        if re.fullmatch(r"[A-Z0-9][A-Z0-9-]*", value.text.strip()):
            number_signals.append(Signal(value.text.strip(), value.text.strip(), value))
    number_signals += line_signals(reader, _INLINE_TRANS_NUMBER, "number")
    transmittal_number = reader.agreed("transmittal_number", number_signals)

    date_values = reader.text.cell_values(("Date sent", "Date"))
    date_values += [
        Located(match.group("text"), line.page, line.located.bbox)
        for match, line in reader.text.line_matches(_INLINE_DATE)
    ]
    transmittal_date = date_field(reader, date_values, "transmittal_date")

    numbers, revisions, actions = _transmittal_item_signals(reader)
    submittal_number = reader.agreed("submittal_number", numbers)
    revision = reader.agreed("revision", revisions)

    def text_field(
        labels: Sequence[str], pattern: re.Pattern[str], name: str
    ) -> Grounded[str] | None:
        values = reader.text.cell_values(labels)
        if values:
            return reader.keep(values[0].text.strip(), values[0].text.strip(), values[0], name)
        matches = reader.text.line_matches(pattern)
        if matches:
            match, line = matches[0]
            printed = match.group("value").strip()
            return reader.keep(printed, printed, line.located, name)
        reader.issue(name, "missing")
        return None

    sender = text_field(SENDER_LABELS, re.compile(r"(?i)\bfrom:\s*(?P<value>.+)$"), "sender")
    recipient = text_field(RECIPIENT_LABELS, re.compile(r"(?i)\bto:\s*(?P<value>.+)$"), "recipient")

    disposition = None
    if actions:
        signals: list[Signal[Disposition]] = []
        for action, where in actions:
            parsed = Disposition.parse(action)
            if parsed is None:
                reader.issue("disposition", "unrecognized", action)
            else:
                signals.append(Signal(parsed, action, where))
        if len(signals) == len(actions):
            disposition = reader.agreed("disposition", signals)

    record = Transmittal(
        doc_id=doc_id,
        transmittal_number=transmittal_number,
        transmittal_date=transmittal_date,
        submittal_number=submittal_number,
        revision=revision,
        disposition=disposition,
        sender=sender,
        recipient=recipient,
    )
    if fallback is not None:
        record = _recover_transmittal(record, reader, fallback)
    return TransmittalExtraction(record=record, issues=reader.issues, report=reader.report)


_FIELDS = {
    "transmittal_number": "Transmittal identifier; copy only the identifier",
    "transmittal_date": "Date the transmittal was sent; copy only the date",
    "submittal_number": "Submittal being forwarded; copy the identifier only",
    "revision": "Revision being forwarded; copy only the letter or number",
    "disposition": "Disposition stated by the transmittal itself; copy the full labelled line",
    "sender": "Sender of the transmittal; copy the name only",
    "recipient": "Recipient of the transmittal; copy the name only",
}


def _transmittal_disposition(text: str) -> Disposition | None:
    label = label_of(text)
    if label not in {"action", "action taken", "disposition", "transmittal disposition"}:
        return None
    return Disposition.parse(labelled_value(text))


def _recover_transmittal(
    record: Transmittal, reader: FieldReader, fallback: ExtractionFallback
) -> Transmittal:
    values = fallback.read(
        reader.source,
        reader.issues,
        reader.report,
        "transmittal",
        missing_fields(_FIELDS, dict(record), reader.issues),
    )
    return record.model_copy(
        update={
            "transmittal_number": record.transmittal_number
            or values.get("transmittal_number", identifier),
            "transmittal_date": record.transmittal_date
            or values.get("transmittal_date", explicit_date, field="transmittal.transmittal_date"),
            "submittal_number": record.submittal_number
            or values.get("submittal_number", identifier, field="transmittal.submittal_number"),
            "revision": record.revision
            or values.get("revision", written_revision, field="transmittal.revision"),
            "disposition": record.disposition
            or values.get(
                "disposition",
                _transmittal_disposition,
                field="transmittal.disposition",
                full_line=True,
            ),
            "sender": record.sender or values.get("sender", str),
            "recipient": record.recipient or values.get("recipient", str),
        }
    )


def read_transmittal(
    data: bytes, *, doc_id: str, sha256: str, fallback: ExtractionFallback | None = None
) -> TransmittalExtraction:
    pages = read_pdf(data)
    return extract_transmittal(
        pages,
        doc_id=doc_id,
        sha256=sha256,
        tables=extract_tables(data, pages),
        fallback=fallback,
    )


__all__ = ["TransmittalExtraction", "extract_transmittal", "read_transmittal"]
