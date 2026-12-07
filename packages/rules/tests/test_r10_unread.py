"""R10 holds a package while any document on file could not be read."""

from __future__ import annotations

from datetime import date

from releasegate_core.enums import DocType, PackageType, Role, RuleStatus
from releasegate_core.records import Addendum, ExtractionIssue, SourceDocument, Stamp

from .test_controlling import g
from .test_r7_r10 import r10, r10_results

SHA = "b" * 64


def document(
    doc_id: str = "scan-1",
    doc_type: DocType = DocType.UNKNOWN,
    *,
    name: str | None = "EPO-2340_rev1_scanned.pdf",
    duplicate_of: str | None = None,
) -> SourceDocument:
    return SourceDocument(
        doc_id=doc_id,
        sha256=SHA,
        doc_type=doc_type,
        file_name=name,
        duplicate_of=duplicate_of,
    )


def unknown(
    doc_id: str = "scan-1", detail: str = "no text layer and OCR is off"
) -> ExtractionIssue:
    return ExtractionIssue(doc_id=doc_id, field="doc_type", reason="unknown", detail=detail)


def addendum(doc_id: str = "add-2") -> Addendum:
    return Addendum(
        doc_id=doc_id,
        number=g("2", "ADDENDUM NO. 2", doc_id),
        issue_date=g(date(2026, 8, 27), "August 27, 2026", doc_id),
        affected_package_types=[PackageType.SWITCHGEAR],
    )


def test_an_unread_scan_holds_the_package_for_the_document_controller() -> None:
    (result,) = r10_results(documents=[document()], issues=[unknown()])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R10.document_unread")
    assert result.subject == "document:scan-1"
    assert "EPO-2340_rev1_scanned.pdf could not be read (no text layer and OCR is off)" in (
        result.detail
    )
    assert result.handoff is not None
    assert result.handoff.role is Role.DOCUMENT_CONTROLLER
    assert "legible rescan of EPO-2340_rev1_scanned.pdf" in result.handoff.evidence_needed


def test_the_unknown_issue_is_not_reported_a_second_time() -> None:
    codes = r10(documents=[document()], issues=[unknown()])
    assert codes == [(RuleStatus.UNRESOLVED, "R10.document_unread")]


def test_a_duplicate_of_a_read_document_is_not_held() -> None:
    duplicate = document("scan-2", duplicate_of="scan-1")
    assert r10(documents=[duplicate]) == [(RuleStatus.PASS, "R10.complete")]


def test_documents_that_were_read_hold_nothing() -> None:
    read = [document("add-2", DocType.ADDENDUM, name="Addendum_02.pdf")]
    assert r10(documents=read, addenda=[addendum()]) == [(RuleStatus.PASS, "R10.complete")]


def test_an_addendum_that_gave_no_record_is_held() -> None:
    fax = document("add-3", DocType.ADDENDUM, name="Addendum_03_fax.pdf")
    (result,) = r10_results(documents=[fax])
    assert (result.status, result.code) == (RuleStatus.UNRESOLVED, "R10.document_unread")
    assert "looks like an addendum" in result.detail


def test_a_transmittal_with_an_empty_stamp_record_is_held() -> None:
    cover = document("cover", DocType.TRANSMITTAL, name="cover.pdf")
    codes = r10(documents=[cover], stamps=[Stamp(doc_id=cover.doc_id)])
    assert (RuleStatus.UNRESOLVED, "R10.document_unread") in codes


def test_a_name_is_used_when_the_file_has_none() -> None:
    (result,) = r10_results(documents=[document(name=None)])
    assert result.detail.startswith("scan-1 could not be read (its kind could not be told)")


def test_a_scan_set_aside_for_its_original_holds_nothing_but_its_stamp() -> None:
    copy = ExtractionIssue(
        doc_id="scan-1", field="submittal_revision", reason="copy", detail="the original is used"
    )
    unreadable = ExtractionIssue(doc_id="scan-1", field="po_number", reason="not_grounded")
    assert r10(issues=[copy, unreadable]) == [(RuleStatus.PASS, "R10.complete")]
    stamp = ExtractionIssue(doc_id="scan-1", field="stamp.reviewer_name", reason="not_grounded")
    codes = r10(issues=[copy, stamp])
    assert codes[0][0] is RuleStatus.UNRESOLVED


def test_a_copy_whose_stamp_was_set_aside_holds_nothing() -> None:
    copies = [
        ExtractionIssue(doc_id="scan-1", field="submittal_revision", reason="copy"),
        ExtractionIssue(doc_id="scan-1", field="stamp", reason="copy"),
    ]
    stamp = ExtractionIssue(doc_id="scan-1", field="stamp.reviewer_name", reason="not_grounded")
    assert r10(issues=[*copies, stamp]) == [(RuleStatus.PASS, "R10.complete")]
