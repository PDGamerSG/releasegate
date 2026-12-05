"""The ingestion pipeline on the synthetic dev packages (RG-043). No network, no model."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from releasegate_core.enums import (
    Disposition,
    DocType,
    EnvelopeStatus,
    ExtractionMethod,
    PackageType,
    Role,
)
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.records import PackageRecords
from releasegate_docai.grounding import find_in_text, is_grounded_in
from releasegate_docai.ingest import (
    DEFAULT_READERS,
    Extracted,
    InputFile,
    PackageTypeError,
    ReadContext,
    Reader,
    folder_files,
    ingest_documents,
    ingest_envelope,
    ingest_folder,
    ingest_package,
    with_readers,
)
from releasegate_docai.ingest.folder import main
from releasegate_docai.mail import parse_mail
from releasegate_docai.pages import read_pdf
from releasegate_docai.sheets.read import read_spreadsheet

from .conftest import DATA, needs_ocr

AS_OF = date(2026, 12, 7)
MOMENT = datetime(2026, 12, 7, 12, tzinfo=UTC)


def _evidence(value: object) -> Iterator[Evidence]:
    if isinstance(value, Evidence):
        yield value
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _evidence(getattr(value, name))
    elif isinstance(value, dict | list):
        items: list[object] = list(value.values() if isinstance(value, dict) else value)  # pyright: ignore[reportUnknownArgumentType, reportUnknownMemberType]
        for item in items:
            yield from _evidence(item)


def _assert_every_citation_holds(records: PackageRecords, folder: Path) -> int:
    """Every citation names a listed document and quotes what that document prints."""
    by_id = {d.doc_id: d for d in records.documents if d.duplicate_of is None and d.file_name}
    paths = {p.name: p for p in [*folder.iterdir(), *(folder.parent / "project").iterdir()]}
    checked = 0
    for evidence in _evidence(records):
        assert evidence.doc_id in by_id, evidence
        document = by_id[evidence.doc_id]
        data = paths[str(document.file_name)].read_bytes()
        assert evidence.sha256 == document.sha256
        suffix = Path(str(document.file_name)).suffix.lower()
        if evidence.page is not None:
            assert is_grounded_in(evidence, read_pdf(data)), evidence.quote
        elif suffix in {".xlsx", ".csv"}:
            book = read_spreadsheet(str(document.file_name), data)
            row = " ".join(
                c.text
                for sheet in book.sheets
                if evidence.sheet in (None, sheet.name)
                for c in sheet.cells
                if c.row == evidence.row
            )
            assert evidence.quote in row, evidence
        elif suffix == ".xer":
            assert evidence.row is not None
            line = data.decode("utf-8").splitlines()[evidence.row - 1]
            assert any(evidence.quote in value for value in line.split("\t")), evidence
        elif suffix == ".xml":
            assert evidence.quote.encode() in data, evidence
        else:
            message = parse_mail(data, file_name=document.file_name)
            source = (
                message.body.new_text
                if evidence.locator == "body"
                else message.headers[str(evidence.locator).removeprefix("header:")]
            )
            assert evidence.quote in source
            assert find_in_text(evidence.quote, source)
        checked += 1
    return checked


def test_alpha_swgr_a_gives_cited_records_and_lists_the_scan(no_ocr: None) -> None:
    folder = DATA / "ALPHA" / "SWGR-A"
    result = ingest_folder(folder, "ALPHA", "SWGR-A", AS_OF)
    records = result.records
    assert records.package_type is PackageType.SWITCHGEAR
    assert result.package_type_basis == "switchgear, named by the package tag SWGR-A"
    assert records.synthetic_data is True
    assert records.as_of == MOMENT
    assert sorted(r.revision.value for r in records.po_revisions) == ["0", "1", "2", "3"]
    assert sorted(r.revision.value for r in records.submittal_revisions) == ["A", "B"]
    assert sorted(s.applies_to_revision.value for s in records.stamps if s.applies_to_revision) == [
        "A",
        "B",
    ]
    assert len(records.transmittals) == 4
    assert [(n.revision, n.note_number) for n in records.review_notes] == [("A", "1"), ("A", "2")]
    assert [u.file_name for u in result.unknown] == ["262300-003_RevB_reviewed_scanned.pdf"]
    assert _assert_every_citation_holds(records, folder) > 50
    # Only empty reader slots, the scan and the second copy of the schedule are reported:
    # the extractors dropped nothing.
    assert {(i.field, i.reason) for i in result.issues} == {
        ("doc_type", "unknown"),
        ("document", "no_reader"),
        ("schedule.activity_code", "duplicate"),
    }


@needs_ocr
def test_a_scan_of_a_native_revision_is_set_aside_with_its_agreeing_stamp() -> None:
    folder = DATA / "ALPHA" / "SWGR-A"
    result = ingest_folder(folder, "ALPHA", "SWGR-A", AS_OF)
    records = result.records
    assert result.unknown == []
    assert sorted(r.revision.value for r in records.submittal_revisions) == ["A", "B"]
    assert all(
        r.revision.evidence.method is ExtractionMethod.NATIVE_TEXT
        for r in records.submittal_revisions
    )
    scan = next(f for f in result.files if f.file_name == "262300-003_RevB_reviewed_scanned.pdf")
    assert scan.doc_type is DocType.SUBMITTAL
    assert scan.records.get("stamps") == 1  # read, and approved like the original
    copies = {i.field: i for i in result.issues if i.reason == "copy"}
    assert set(copies) == {"submittal_revision", "stamp"}
    assert {i.doc_id for i in copies.values()} == {scan.doc_id}
    assert "revision B of 26 23 00-003" in (copies["submittal_revision"].detail or "")
    assert all(s.method is ExtractionMethod.NATIVE_TEXT for s in records.stamps)
    approved = [s for s in records.stamps if s.disposition is not None]
    assert Disposition.APPROVED in {s.disposition.value for s in approved if s.disposition}
    _assert_every_citation_holds(records, folder)


def test_alpha_gen_1_reads_the_closure_and_ignores_the_request() -> None:
    folder = DATA / "ALPHA" / "GEN-1"
    result = ingest_folder(folder, "ALPHA", "GEN-1", AS_OF)
    records = result.records
    assert records.package_type is PackageType.GENERATOR
    (note,) = records.review_notes
    assert (note.submittal_number, note.revision, note.note_number) == ("26 32 13-001", "A", "1")
    (closure,) = records.note_closures
    assert closure.note_numbers == ["1"]
    assert closure.closes is True
    assert closure.closed_by is not None
    assert closure.closed_by.value == "Bram Zielinski"
    assert closure.closer_role is not None
    assert closure.closer_role.value is Role.ENGINEER_OF_RECORD
    emails = [d for d in records.documents if d.doc_type is DocType.EMAIL]
    assert len(emails) == 2
    assert all(d.received_at is not None for d in emails)
    assert result.unknown == []
    _assert_every_citation_holds(records, folder)


def test_alpha_swbd_1_keep_open_reply_and_photo() -> None:
    folder = DATA / "ALPHA" / "SWBD-1"
    result = ingest_folder(folder, "ALPHA", "SWBD-1", AS_OF)
    (closure,) = result.records.note_closures
    assert closure.closes is False
    assert [n.note_number for n in result.records.review_notes] == ["1", "2"]
    assert [u.file_name for u in result.unknown] == ["262413-001_RevA_reviewed_photo.jpg"]
    _assert_every_citation_holds(result.records, folder)


def test_beta_swgr_b1_memorandum_notes_and_the_unreadable_fax(no_ocr: None) -> None:
    folder = DATA / "BETA" / "SWGR-B1"
    result = ingest_folder(folder, "BETA", "SWGR-B1", AS_OF)
    records = result.records
    assert [(n.revision, n.note_number) for n in records.review_notes] == [("0", "1"), ("0", "2")]
    assert all(n.category is None for n in records.review_notes)
    assert [u.file_name for u in result.unknown] == ["262300-018_Rev0_reviewed_fax.pdf"]
    assert records.note_closures == []
    _assert_every_citation_holds(records, folder)


def test_early_release_email_is_read_as_an_authorization_and_an_email() -> None:
    folder = DATA / "ALPHA" / "SWGR-B"
    result = ingest_folder(folder, "ALPHA", "SWGR-B", AS_OF)
    report = next(f for f in result.files if f.file_name == "swgr-b-early-release-2.eml")
    assert report.doc_type is DocType.EARLY_RELEASE
    assert report.readers == [
        "note_closures",
        "delegation",
        "early_release",
        "deposit",
        "written_approval",
    ]
    assert report.records == {"release_authorizations": 1}
    (release,) = result.records.release_authorizations
    assert release.sections == [1, 2]
    assert not any(i.doc_id == report.doc_id for i in result.issues)
    assert result.records.note_closures == []
    _assert_every_citation_holds(result.records, folder)


def test_project_files_give_the_matrix_the_schedule_and_the_quote() -> None:
    folder = DATA / "ALPHA" / "XFMR-2"
    records = ingest_folder(folder, "ALPHA", "XFMR-2", AS_OF).records
    assert len(records.authority_entries) == 4
    assert len(records.schedule_activities) == 44  # the XER; its XML copy is not read twice
    assert len({a.activity_code for a in records.schedule_activities}) == 44
    (quote,) = records.quotes
    assert quote.clock_basis is None
    assert quote.supplier_question
    assert records.commercial is not None
    assert records.commercial.price_confirmed is not None
    assert records.commercial.price_confirmed.value is True
    _assert_every_citation_holds(records, folder)


def test_the_same_bytes_under_two_names_give_one_record() -> None:
    result = ingest_folder(DATA / "ALPHA" / "UPS-1", "ALPHA", "UPS-1", AS_OF)
    records = result.records
    assert sorted(r.revision.value for r in records.po_revisions) == ["0", "1"]
    duplicate = next(d for d in records.documents if d.duplicate_of is not None)
    original = next(
        d for d in records.documents if d.duplicate_of is None and d.sha256 == duplicate.sha256
    )
    assert duplicate.file_name == "PO1012 revised delivery.pdf"
    assert duplicate.duplicate_of == original.doc_id
    assert original.file_name == "PO-ALPHA-1012_rev1.pdf"
    report = next(f for f in result.files if f.duplicate_of is not None)
    assert report.readers == []
    assert report.records == {}


def test_ingesting_twice_gives_identical_records() -> None:
    first = ingest_folder(DATA / "ALPHA" / "GEN-1", "ALPHA", "GEN-1", AS_OF)
    second = ingest_folder(DATA / "ALPHA" / "GEN-1", "ALPHA", "GEN-1", AS_OF)
    assert first.model_dump_json() == second.model_dump_json()
    assert all(f.classified_by != "model" for f in first.files)
    assert first.model_usage == []


def _files(tag: str, *names: str) -> list[InputFile]:
    return [InputFile(n, (DATA / "ALPHA" / tag / n).read_bytes()) for n in names]


def test_package_type_comes_from_the_documents_when_the_tag_names_none() -> None:
    files = _files("SWGR-A", "PO-ALPHA-1001_rev3.pdf", "262300-003_RevB_reviewed.pdf")
    result = ingest_package(files, project_id="ALPHA", package_id="SWGR-A", as_of=MOMENT)
    assert result.records.package_type is PackageType.SWITCHGEAR
    opaque = ingest_package(
        files, project_id="ALPHA", package_id="Lineup 7", as_of=MOMENT, readers=_no_tag_check()
    )
    assert opaque.records.package_type is PackageType.SWITCHGEAR
    assert "attribute catalog" in opaque.package_type_basis


def _no_tag_check() -> dict[DocType, tuple[Reader, ...]]:
    """Default readers with package tags removed, so a package called "Lineup 7" keeps
    the SWGR-A documents."""

    def untagged(reader: Reader) -> Reader:
        def read(data: bytes, context: ReadContext) -> Extracted:
            found = reader.read(data, context)
            found.po_revisions = [
                r.model_copy(update={"package_tag": None}) for r in found.po_revisions
            ]
            found.submittal_revisions = [
                r.model_copy(update={"package_tag": None}) for r in found.submittal_revisions
            ]
            return found

        return Reader(reader.name, read)

    return {t: tuple(untagged(r) for r in readers) for t, readers in DEFAULT_READERS.items()}


def test_a_package_type_that_cannot_be_inferred_is_an_error_not_a_guess() -> None:
    files = _files("GEN-1", "gen-1-comment-1-2.eml")
    with pytest.raises(PackageTypeError, match="Pass package_type"):
        ingest_package(files, project_id="ALPHA", package_id="Lineup 7", as_of=MOMENT)
    given = ingest_package(
        files,
        project_id="ALPHA",
        package_id="Lineup 7",
        as_of=MOMENT,
        package_type=PackageType.GENERATOR,
    )
    assert given.package_type_basis == "generator, given by the caller"


def test_a_misfiled_purchase_order_is_left_out() -> None:
    files = _files("SWGR-A", "PO-ALPHA-1001_rev3.pdf") + _files("GEN-1", "PO-ALPHA-1015_rev0.pdf")
    result = ingest_package(files, project_id="ALPHA", package_id="SWGR-A", as_of=MOMENT)
    assert [r.po_number.value for r in result.records.po_revisions] == ["PO-ALPHA-1001"]
    assert any(i.reason == "other_package" for i in result.issues)


def _beta(tag: str, *names: str) -> list[InputFile]:
    return [InputFile(n, (DATA / "BETA" / tag / n).read_bytes()) for n in names]


def test_a_deposit_counts_only_for_the_order_it_names() -> None:
    own = _beta("SWBD-B1", "PO-BETA-2001_rev0.pdf", "swbd-b1-deposit-1.eml")
    result = ingest_package(own, project_id="BETA", package_id="SWBD-B1", as_of=MOMENT)
    commercial = result.records.commercial
    assert commercial is not None
    assert commercial.deposit_paid is not None
    assert commercial.deposit_paid.value is True
    assert "PO-BETA-2001" in commercial.deposit_paid.evidence.quote
    assert commercial.price_confirmed is not None  # from the executed order
    report = next(f for f in result.files if f.file_name == "swbd-b1-deposit-1.eml")
    assert report.records == {"deposits": 1}

    other = _beta("ATS-B1", "PO-BETA-2010_rev0.pdf") + _beta("SWBD-B1", "swbd-b1-deposit-1.eml")
    result = ingest_package(other, project_id="BETA", package_id="ATS-B1", as_of=MOMENT)
    commercial = result.records.commercial
    assert commercial is None or commercial.deposit_paid is None
    (set_aside,) = [i for i in result.issues if i.reason == "other_order"]
    assert "PO-BETA-2001" in (set_aside.detail or "")


@needs_ocr
def test_a_faxed_copy_whose_stamp_reads_the_same_is_set_aside_whole() -> None:
    folder = DATA / "BETA" / "SWGR-B1"
    result = ingest_folder(folder, "BETA", "SWGR-B1", AS_OF)
    fax = next(f for f in result.files if f.file_name == "262300-018_Rev0_reviewed_fax.pdf")
    assert fax.doc_type is DocType.SUBMITTAL
    assert {s.doc_id for s in result.records.stamps} != {fax.doc_id}
    assert all(s.doc_id != fax.doc_id for s in result.records.stamps)
    copies = {(i.field, i.reason) for i in result.issues if i.doc_id == fax.doc_id}
    assert {("submittal_revision", "copy"), ("stamp", "copy")} <= copies


def test_unknown_files_are_listed_not_read_and_need_a_person() -> None:
    files = [
        *_files("GEN-1", "PO-ALPHA-1015_rev0.pdf"),
        InputFile("site photo.jpg", b"\xff\xd8\xff"),
    ]
    outcome = ingest_documents(files, project_id="ALPHA", package_id="GEN-1", as_of=MOMENT)
    (unknown,) = outcome.result.unknown
    assert unknown.file_name == "site photo.jpg"
    envelope = outcome.envelope
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.handoff is not None
    assert envelope.handoff.role is Role.DOCUMENT_CONTROLLER
    assert envelope.confidence == 0.5
    assert envelope.result["records"] == {"po_revisions": 1, "commercial": 1}


def test_a_complete_run_is_ok() -> None:
    files = _files("GEN-1", "PO-ALPHA-1015_rev0.pdf", "263213-001_RevA_comments.pdf")
    result = ingest_package(files, project_id="ALPHA", package_id="GEN-1", as_of=MOMENT)
    envelope = ingest_envelope(result, run_id=new_id(IdPrefix.RUN))
    assert envelope.status is EnvelopeStatus.OK
    assert envelope.tool.value == "ingest_documents"
    assert envelope.confidence == 1.0


def test_a_plugged_reader_fills_its_slot_and_a_failing_reader_is_contained() -> None:
    seen: list[ReadContext] = []

    def quote(data: bytes, context: ReadContext) -> Extracted:
        seen.append(context)
        return Extracted()

    def broken(data: bytes, context: ReadContext) -> Extracted:
        raise RuntimeError("boom")

    registry = with_readers(
        DEFAULT_READERS,
        quote=(Reader("quote", quote),),
        purchase_order=(Reader("broken", broken), *DEFAULT_READERS[DocType.PURCHASE_ORDER]),
    )
    files = _files("GEN-1", "Q-GN-5502.pdf", "PO-ALPHA-1015_rev0.pdf")
    result = ingest_package(
        files, project_id="ALPHA", package_id="GEN-1", as_of=MOMENT, readers=registry
    )
    assert [c.doc_type for c in seen] == [DocType.QUOTE]
    assert seen[0].package_type is PackageType.GENERATOR
    assert not any(i.reason == "no_reader" for i in result.issues)
    assert [(i.field, i.reason, i.detail) for i in result.issues] == [
        ("broken", "reader_failed", "RuntimeError")
    ]
    assert len(result.records.po_revisions) == 1


def test_email_attachments_are_routed_like_any_file() -> None:
    message = EmailMessage()
    message["From"] = "Bram Zielinski <b.zielinski@aldermoor.example>"
    message["To"] = "Nikhil Deverell <n.deverell@glenwarrick.example>"
    message["Subject"] = "GEN-1 review comments"
    message["Date"] = "Fri, 19 Jun 2026 10:00:00 +0530"
    message.set_content("Our review comments are attached.")
    comments = (DATA / "ALPHA/GEN-1/263213-001_RevA_comments.pdf").read_bytes()
    message.add_attachment(comments, maintype="application", subtype="pdf", filename="comments.pdf")
    result = ingest_package(
        [InputFile("review.eml", message.as_bytes())],
        project_id="ALPHA",
        package_id="GEN-1",
        as_of=MOMENT,
    )
    email_report, attachment = result.files
    assert attachment.file_name == "comments.pdf"
    assert attachment.parent_doc_id == email_report.doc_id
    assert attachment.doc_type is DocType.REVIEW_COMMENTS
    assert [n.note_number for n in result.records.review_notes] == ["1"]


def test_as_of_needs_a_time_zone() -> None:
    with pytest.raises(ValueError, match="time zone"):
        ingest_package([], project_id="ALPHA", package_id="GEN-1", as_of=datetime(2026, 12, 7))


def test_folder_files_include_the_project_folder_and_skip_the_manifest() -> None:
    names = [f.name for f in folder_files(DATA / "ALPHA", "XFMR-2")]
    assert "ALPHA_authority_matrix_rev0.xlsx" in names
    assert "T-0144.pdf" in names
    assert "manifest.json" not in names


def test_command_line_prints_the_package_records(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            str(DATA / "ALPHA" / "GEN-1"),
            "--project",
            "ALPHA",
            "--package",
            "GEN-1",
            "--as-of",
            "2026-12-07",
        ]
    )
    assert code == 0
    records = PackageRecords.model_validate_json(capsys.readouterr().out)
    assert records.package_id == "GEN-1"
    assert len(records.note_closures) == 1


def test_command_line_envelope_and_errors(capsys: pytest.CaptureFixture[str]) -> None:
    folder = str(DATA / "ALPHA" / "GEN-1")
    assert (
        main(
            [
                folder,
                "--project",
                "ALPHA",
                "--package",
                "GEN-1",
                "--as-of",
                "2026-12-07T09:00:00+05:30",
                "--envelope",
            ]
        )
        == 0
    )
    output: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert output["envelope"]["schema"] == "releasegate/1.0"
    assert output["envelope"]["tool"] == "ingest_documents"
    assert (
        main(
            [
                str(DATA / "ALPHA" / "nowhere"),
                "--project",
                "ALPHA",
                "--package",
                "X",
                "--as-of",
                "2026-12-07",
            ]
        )
        == 2
    )
