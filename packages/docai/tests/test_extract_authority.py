"""Authority matrix rows from the synthetic workbooks and from small built workbooks:
roles, package types, actions, value limits and dates, each cited by sheet, row and column.
"""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

from openpyxl.worksheet.worksheet import Worksheet

from releasegate_core.enums import AuthorityAction, ExtractionMethod, PackageType, Role
from releasegate_core.records import AuthorityEntry
from releasegate_docai.extract.authority import AuthorityMatrixExtraction, read_authority_matrix

from .conftest import DATA
from .sheet_builders import xlsx

ALL_TYPES = list(PackageType)
HEADER = [
    "Name",
    "Role",
    "Package types",
    "Approve submittals",
    "Release to manufacture",
    "Early release",
    "Approve PO changes",
    "Value limit (USD)",
    "Effective from",
    "Effective to",
]


def _read(data: bytes, file_name: str | None = None) -> AuthorityMatrixExtraction:
    return read_authority_matrix(
        data, doc_id="doc_m", sha256=hashlib.sha256(data).hexdigest(), file_name=file_name
    )


def _matrix(path: str) -> tuple[list[AuthorityEntry], bytes]:
    data = (DATA / path).read_bytes()
    extraction = _read(data, path.rsplit("/", 1)[-1])
    assert extraction.issues == []
    return extraction.entries, data


def _by_name(entries: list[AuthorityEntry]) -> dict[str, AuthorityEntry]:
    return {e.person_name.value: e for e in entries}


def _built(*rows: list[object]) -> AuthorityMatrixExtraction:
    def fill(ws: Worksheet) -> None:
        ws.append(["Approval authority matrix"])
        ws.append([])
        ws.append(HEADER)
        for row in rows:
            ws.append(row)

    return _read(xlsx(fill), "matrix.xlsx")


def test_alpha_matrix_reads_every_row_with_cell_citations() -> None:
    entries, data = _matrix("ALPHA/project/ALPHA_authority_matrix_rev0.xlsx")
    assert [(e.person_name.value, e.role.value) for e in entries] == [
        ("Bram Zielinski", Role.ENGINEER_OF_RECORD),
        ("Zara Iyengar", Role.ENGINEER_OF_RECORD),
        ("Wren Yardley", Role.OWNER_REPRESENTATIVE),
        ("Carys Yardley", Role.PROCUREMENT_MANAGER),
    ]
    rows = _by_name(entries)
    eor = rows["Bram Zielinski"]
    assert eor.actions == [AuthorityAction.APPROVE_SUBMITTAL]
    assert eor.value_limit is None  # "No limit"
    assert eor.end_date is None  # "Until revoked"
    assert eor.effective_date is not None
    assert eor.effective_date.value == date(2026, 3, 16)
    assert eor.package_types == ALL_TYPES

    owner = rows["Wren Yardley"]
    assert owner.actions == [AuthorityAction.RELEASE_TO_MANUFACTURE, AuthorityAction.EARLY_RELEASE]
    assert owner.value_limit is not None
    assert owner.value_limit.value == Decimal(5_000_000)
    assert owner.value_limit.unit == "USD"

    evidence = owner.role.evidence
    assert evidence.doc_id == "doc_m"
    assert evidence.sha256 == hashlib.sha256(data).hexdigest()
    assert evidence.method is ExtractionMethod.SPREADSHEET
    assert (evidence.sheet, evidence.row, evidence.column) == ("Authority matrix", 9, "B")
    assert evidence.quote == "owner representative"
    assert owner.actions_evidence is not None
    assert (owner.actions_evidence.row, owner.actions_evidence.column) == (9, "F")
    assert owner.value_limit.evidence.quote == "5,000,000"
    assert rows["Carys Yardley"].actions == [AuthorityAction.APPROVE_CHANGE_ORDER]


def test_beta_matrix_keeps_a_package_restriction() -> None:
    entries, _ = _matrix("BETA/project/BETA_authority_matrix_rev1.xlsx")
    assert len(entries) == 5
    rows = _by_name(entries)
    pm = rows["Orla Ugarte"]
    assert pm.role.value is Role.PROJECT_MANAGER
    assert pm.package_types == [PackageType.GENERATOR]
    assert pm.package_types_evidence is not None
    assert pm.package_types_evidence.quote == "generator"
    assert pm.actions == [AuthorityAction.APPROVE_SUBMITTAL]
    early = rows["Bram Eskildsen"]
    assert early.actions == [AuthorityAction.EARLY_RELEASE]
    assert early.value_limit is not None
    assert early.value_limit.value == Decimal(1_500_000)


def test_delta_matrix_reads_its_limits_and_dates() -> None:
    entries, _ = _matrix("DELTA/project/DELTA_authority_matrix_rev0.xlsx")
    rows = _by_name(entries)
    assert sorted(rows) == [
        "Carys Lindqvist",
        "Carys Zielinski",
        "Yusuf Szymanski",
        "Yusuf Zielinski",
    ]
    owner = rows["Yusuf Zielinski"]
    assert owner.value_limit is not None
    assert owner.value_limit.value == Decimal(6_000_000)
    assert all(e.effective_date and e.effective_date.value == date(2026, 1, 26) for e in entries)


def test_dated_end_and_named_package_list() -> None:
    extraction = _built(
        ["Ada Quill", "EOR", "switchgear, switchboard", "Y", "", "", "", "No limit",
         "2026-01-05", "2026-06-30"],
    )  # fmt: skip
    assert extraction.issues == []
    (entry,) = extraction.entries
    assert entry.role.value is Role.ENGINEER_OF_RECORD
    assert entry.package_types == [PackageType.SWITCHGEAR, PackageType.SWITCHBOARD]
    assert entry.end_date is not None
    assert entry.end_date.value == date(2026, 6, 30)


def test_an_unknown_role_or_package_word_drops_the_row_with_an_issue() -> None:
    extraction = _built(
        ["Ada Quill", "site superintendent", "switchgear", "Y", "", "", "", "No limit",
         "2026-01-05", "Until revoked"],
        ["Ben Ode", "project manager", "switchgear, chillers", "Y", "", "", "", "No limit",
         "2026-01-05", "Until revoked"],
        ["Cy Lund", "project manager", "ups", "Y", "", "", "", "No limit",
         "2026-01-05", "Until revoked"],
    )  # fmt: skip
    assert [e.person_name.value for e in extraction.entries] == ["Cy Lund"]
    reasons = [(i.field, i.reason) for i in extraction.issues]
    assert reasons == [("role", "unknown_role"), ("package_types", "unknown_package_type")]
    assert "chillers" in (extraction.issues[1].detail or "")


def test_a_blank_or_unreadable_limit_never_becomes_no_limit() -> None:
    extraction = _built(
        ["Ada Quill", "owner representative", "All", "", "Y", "", "", "",
         "2026-01-05", "Until revoked"],
        ["Ben Ode", "owner representative", "All", "", "Y", "", "", "about a million",
         "2026-01-05", "Until revoked"],
    )  # fmt: skip
    assert extraction.entries == []
    assert {i.field for i in extraction.issues} == {"value_limit"}
    assert len(extraction.issues) == 2


def test_all_packages_means_unrestricted() -> None:
    extraction = _built(
        ["Ada Quill", "owner representative", "All", "", "Y", "Y", "", "250,000",
         "2026-01-05", "Until revoked"],
    )  # fmt: skip
    (entry,) = extraction.entries
    assert entry.package_types == []
    assert entry.package_types_evidence is not None
    assert entry.package_types_evidence.quote == "All"


def test_a_workbook_without_a_matrix_gives_an_issue() -> None:
    def fill(ws: Worksheet) -> None:
        ws.append(["Item", "Qty"])
        ws.append(["Cable", 4])

    extraction = _read(xlsx(fill), "other.xlsx")
    assert extraction.entries == []
    assert [(i.field, i.reason) for i in extraction.issues] == [("authority_matrix", "no_matrix")]


def test_an_unknown_file_gives_an_issue() -> None:
    extraction = _read(b"%PDF-1.7 not a workbook", "matrix.pdf")
    assert extraction.entries == []
    assert [(i.field, i.reason) for i in extraction.issues] == [("document", "unreadable")]


def test_a_wrong_hash_is_refused() -> None:
    data = (DATA / "ALPHA/project/ALPHA_authority_matrix_rev0.xlsx").read_bytes()
    extraction = read_authority_matrix(data, doc_id="doc_m", sha256="0" * 64)
    assert extraction.entries == []
    assert [(i.field, i.reason) for i in extraction.issues] == [("document", "hash_mismatch")]
