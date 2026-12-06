"""Authority matrix extraction: one :class:`AuthorityEntry` per person row, cited by cell.

A matrix is a spreadsheet with a header row (``Name | Role | Package types | Approve
submittals | Release to manufacture | Early release | Approve PO changes | Value limit
(USD) | Effective from | Effective to``) under a few title rows. Columns are found by
their headings, so the column order and the title rows do not matter.

The matrix grants authority, so a row is never widened by a value that could not be
read: the record's empty package list means "every package", ``None`` as a value limit
means "no limit" and ``None`` as an end date means "until revoked". A row whose package
types, value limit or dates cannot be read exactly (an unknown package word, a blank or
unreadable limit, an unreadable date) is dropped with an issue rather than kept with a
wider grant than the matrix gives. Only words that say so (``All``, ``No limit``,
``Until revoked``) give the open values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from releasegate_core.enums import AuthorityAction, PackageType, Role
from releasegate_core.evidence import Evidence
from releasegate_core.records import AuthorityEntry, ExtractionIssue, Grounded
from releasegate_docai.extract.vocab import (
    action_for_header,
    actions_in_text,
    parse_package_types,
    parse_role,
)
from releasegate_docai.sheets import (
    Cell,
    SheetRow,
    SheetTable,
    Spreadsheet,
    SpreadsheetError,
    find_table,
    normalize_header,
    read_bool,
    read_date,
    read_decimal,
    read_spreadsheet,
    read_text,
)

NAME_HEADERS = ("Name", "Person", "Approver", "Full name", "Signatory")
ROLE_HEADERS = ("Role", "Project role", "Title", "Position", "Capacity")
PACKAGE_HEADERS = ("Package types", "Package type", "Packages", "Equipment types", "Equipment")
SCOPE_HEADERS = ("Scope", "Authority", "Actions", "Delegated authority", "Notes")
FROM_HEADERS = ("Effective from", "Valid from", "Effective date", "Start date", "From", "Start")
TO_HEADERS = (
    "Effective to",
    "Valid to",
    "Valid until",
    "End date",
    "Expires",
    "To",
    "End",
    "Until",
)
LIMIT_HEADER = re.compile(
    r"^(?:value\s+limit|approval\s+limit|limit|max(?:imum)?\s+value|authority\s+limit)"
    r"(?:\s+(?P<unit>[a-z]{3}))?$"
)
NO_LIMIT = frozenset({"no limit", "unlimited", "none", "no cap", "not limited", "any value"})
OPEN_ENDED = frozenset(
    {"until revoked", "until further notice", "open", "open ended", "ongoing", "none", "n a"}
)
_EXPECTED = (
    *NAME_HEADERS,
    *ROLE_HEADERS,
    *PACKAGE_HEADERS,
    *FROM_HEADERS,
    *TO_HEADERS,
    "Value limit",
    "Approve submittals",
    "Release to manufacture",
    "Early release",
    "Approve PO changes",
)


@dataclass(frozen=True, slots=True)
class AuthorityMatrixExtraction:
    """The rows read from one authority matrix and the issues met reading it."""

    entries: list[AuthorityEntry] = field(default_factory=list[AuthorityEntry])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])


def _column(table: SheetTable, names: tuple[str, ...]) -> str | None:
    return next((normalize_header(n) for n in names if normalize_header(n) in table.headers), None)


@dataclass(frozen=True, slots=True)
class _Columns:
    name: str
    role: str
    packages: str | None
    scope: str | None
    start: str | None
    end: str | None
    limit: str | None
    unit: str | None
    actions: dict[str, AuthorityAction]

    @classmethod
    def of(cls, table: SheetTable) -> _Columns | None:
        name = _column(table, NAME_HEADERS)
        role = _column(table, ROLE_HEADERS)
        if name is None or role is None:
            return None
        limit = unit = None
        for label in table.headers:
            if match := LIMIT_HEADER.match(label):
                limit, unit = label, (match.group("unit") or "").upper() or None
                break
        actions = {
            label: action
            for label, cell in table.headers.items()
            if (action := action_for_header(cell.text)) is not None
        }
        return cls(
            name=name,
            role=role,
            packages=_column(table, PACKAGE_HEADERS),
            scope=_column(table, SCOPE_HEADERS),
            start=_column(table, FROM_HEADERS),
            end=_column(table, TO_HEADERS),
            limit=limit,
            unit=unit,
            actions=actions,
        )


class _RowReader:
    def __init__(self, doc_id: str, row: SheetRow, issues: list[ExtractionIssue]) -> None:
        self.doc_id = doc_id
        self.row = row
        self.issues = issues
        self.dropped = False

    def drop(self, cell: Cell | None, name: str, reason: str, detail: str) -> None:
        where = cell.label if cell is not None else f"row {self.row.row}"
        self.issues.append(
            ExtractionIssue(
                doc_id=self.doc_id,
                field=name,
                reason=reason,
                detail=f"{where}: {detail}; the row is not used",
            )
        )
        self.dropped = True

    def keep[T](
        self, result: Grounded[T] | ExtractionIssue | None, name: str
    ) -> Grounded[T] | None:
        if isinstance(result, ExtractionIssue):
            self.issues.append(result)
            self.dropped = True
            return None
        return result

    def cell(self, label: str | None) -> Cell | None:
        return self.row.cells.get(label) if label is not None else None


def _limit(reader: _RowReader, columns: _Columns) -> Grounded[Decimal] | None:
    cell = reader.cell(columns.limit)
    if columns.limit is None:
        return None
    if cell is None or cell.is_blank:
        reader.drop(cell, "value_limit", "missing", "the value limit is blank")
        return None
    if cell.text.strip().lower() in NO_LIMIT:
        return None
    return reader.keep(read_decimal(cell, "value_limit", unit=columns.unit), "value_limit")


def _end(reader: _RowReader, columns: _Columns) -> Grounded[date] | None:
    cell = reader.cell(columns.end)
    if cell is None or cell.is_blank:
        return None
    if " ".join(re.findall(r"[a-z]+", cell.text.lower())) in OPEN_ENDED:
        return None
    return reader.keep(read_date(cell, "end_date"), "end_date")


def _entry(
    doc_id: str, row: SheetRow, columns: _Columns, issues: list[ExtractionIssue]
) -> AuthorityEntry | None:
    reader = _RowReader(doc_id, row, issues)
    name = reader.keep(read_text(reader.cell(columns.name), "person_name"), "person_name")
    role_text = reader.keep(read_text(reader.cell(columns.role), "role"), "role")
    if name is None or role_text is None:
        if not reader.dropped:
            reader.drop(None, "person_name" if name is None else "role", "missing", "blank")
        return None
    role = parse_role(role_text.value)
    if role is None:
        reader.drop(reader.cell(columns.role), "role", "unknown_role", repr(role_text.value))
        return None

    package_types: list[PackageType] = []
    package_evidence: Evidence | None = None
    package_cell = reader.cell(columns.packages)
    if columns.packages is not None:
        text = reader.keep(read_text(package_cell, "package_types"), "package_types")
        if text is None:
            if not reader.dropped:
                reader.drop(package_cell, "package_types", "missing", "the package types are blank")
            return None
        parsed = parse_package_types(text.value)
        if parsed is not None:
            package_types, unknown = parsed
            if unknown or not package_types:
                reader.drop(package_cell, "package_types", "unknown_package_type", repr(unknown))
                return None
        package_evidence = text.evidence

    actions: list[AuthorityAction] = []
    actions_evidence: Evidence | None = None
    for label, action in columns.actions.items():
        allowed = reader.keep(read_bool(reader.cell(label), "actions"), "actions")
        if allowed is not None and allowed.value:
            actions.append(action)
            actions_evidence = actions_evidence or allowed.evidence
    scope = reader.keep(read_text(reader.cell(columns.scope), "scope"), "scope")
    if not columns.actions and scope is not None:
        actions = actions_in_text(scope.value)
        actions_evidence = scope.evidence if actions else None

    entry = AuthorityEntry(
        doc_id=doc_id,
        person_name=name,
        role=Grounded[Role](value=role, evidence=role_text.evidence),
        package_types=package_types,
        package_types_evidence=package_evidence,
        actions=[a for a in AuthorityAction if a in actions],
        actions_evidence=actions_evidence,
        value_limit=_limit(reader, columns),
        scope=scope,
        effective_date=reader.keep(
            read_date(reader.cell(columns.start), "effective_date"), "effective_date"
        ),
        end_date=_end(reader, columns),
    )
    return None if reader.dropped else entry


def extract_authority_matrix(book: Spreadsheet) -> AuthorityMatrixExtraction:
    """Every readable person row of every sheet that has a name and a role column."""
    entries: list[AuthorityEntry] = []
    issues: list[ExtractionIssue] = []
    for sheet in book.sheets:
        table = find_table(sheet, _EXPECTED)
        columns = _Columns.of(table) if table is not None else None
        if table is None or columns is None:
            continue
        for row in table.rows:
            entry = _entry(book.doc_id, row, columns, issues)
            if entry is not None:
                entries.append(entry)
    if not entries and not issues:
        issues.append(
            ExtractionIssue(
                doc_id=book.doc_id,
                field="authority_matrix",
                reason="no_matrix",
                detail="no sheet has a name and a role column",
            )
        )
    return AuthorityMatrixExtraction(entries=entries, issues=issues)


def read_authority_matrix(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> AuthorityMatrixExtraction:
    """Read an authority matrix from an xlsx workbook or a CSV file.

    ``sha256`` must be the hash of ``data``; cell citations carry it.
    """
    name = file_name or ("matrix.xlsx" if data.startswith(b"PK") else "matrix.csv")
    try:
        book = read_spreadsheet(name, data, doc_id=doc_id)
    except SpreadsheetError as error:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="unreadable", detail=f"{name}: {error}"
        )
        return AuthorityMatrixExtraction(issues=[issue])
    if book.sha256 != sha256:
        issue = ExtractionIssue(
            doc_id=doc_id, field="document", reason="hash_mismatch", detail="sha256 differs"
        )
        return AuthorityMatrixExtraction(issues=[issue])
    return extract_authority_matrix(book)


__all__ = ["AuthorityMatrixExtraction", "extract_authority_matrix", "read_authority_matrix"]
