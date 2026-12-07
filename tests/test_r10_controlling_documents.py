"""Synthetic judge uploads through classification, extraction and readiness."""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas

from releasegate_core.enums import DocType, EnvelopeStatus, PackageType, Role, RuleStatus
from releasegate_core.envelope import Envelope
from releasegate_core.policy import EarlyReleasePolicy, Policy, load_policy
from releasegate_core.records import PackageRecords
from releasegate_docai.ingest import IngestResult, InputFile, folder_files, ingest_package
from releasegate_rules.readiness import check_release_readiness

ROOT = Path(__file__).resolve().parents[1]
AS_OF = datetime(2026, 12, 7, tzinfo=UTC)


def _pdf(title: str, *groups: str | list[tuple[str, str]]) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=(720, 950))
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(60, 900, title)
    canvas.setFont("Helvetica", 12)
    y = 866
    for group in groups:
        if isinstance(group, str):
            canvas.drawString(60, y, group)
            y -= 21
            continue
        for label, value in group:
            canvas.rect(60, y - 5, 242, 24)
            canvas.rect(302, y - 5, 272, 24)
            canvas.drawString(67, y + 3, label)
            canvas.drawString(309, y + 3, value)
            y -= 24
        y -= 26
    canvas.drawString(60, 50, "SYNTHETIC FIXTURE")
    canvas.save()
    return buffer.getvalue()


def _order(
    revision: str = "0",
    status: str = "Executed",
    issue_date: str = "21/07/2026",
    rating: tuple[str, str] = ("Main breaker trip", "2000AT"),
) -> bytes:
    return _pdf(
        "PURCHASE ORDER",
        [
            ("PO Number", "NA-74008"),
            ("Revision", revision),
            ("Issue date", issue_date),
            ("Status", status),
            ("Package", "SWGR-47 - North annex switchgear"),
            ("Order total", "USD 520,000"),
        ],
        [
            ("Attribute", "Requirement"),
            ("System voltage", "0.48 kV"),
            ("Main bus ampacity", "2.5 kA"),
            rating,
        ],
        "Authorized signature: /s/ Evan Alder",
    )


def _submittal(rating: tuple[str, str] = ("Main breaker trip", "2000AT")) -> bytes:
    return _pdf(
        "SHOP DRAWING SUBMITTAL",
        [
            ("Submittal No.", "26 23 00-074"),
            ("Revision", "C"),
            ("Date", "6 Aug 2026"),
            ("Equipment", "SWGR-47 - North annex switchgear"),
            ("Reference PO", "NA-74008"),
        ],
        [
            ("Rating", "Value"),
            ("System voltage", "480 V"),
            ("Main bus ampacity", "2,500 A"),
            rating,
        ],
        "SHOP DRAWING REVIEW",
        "[X] NO EXCEPTIONS TAKEN",
        "[ ] REJECTED",
        "Reviewed by: Isha Alder",
        "Role: Engineer of Record",
        "Date: 17 Aug 2026",
        "Submittal No. 26 23 00-074 Rev C",
    )


@pytest.fixture
def north_files() -> list[InputFile]:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Authority matrix"
    sheet.append(
        ["Name", "Role", "Package types", "Approve submittals", "Effective from", "Value limit USD"]
    )
    sheet.append(
        ["Isha Alder", "Engineer of Record", "Switchgear", "Yes", datetime(2026, 1, 1), "No limit"]
    )
    buffer = BytesIO()
    book.save(buffer)
    return [
        InputFile("authority.xlsx", buffer.getvalue()),
        InputFile("order.pdf", _order()),
        InputFile("vendor-drawing.pdf", _submittal()),
    ]


def _ingest(files: list[InputFile], package: str = "SWGR-47") -> IngestResult:
    return ingest_package(
        files,
        project_id="ALPHA",
        package_id=package,
        package_type=PackageType.GENERATOR if package == "GEN-1" else PackageType.SWITCHGEAR,
        as_of=AS_OF,
        synthetic_data=True,
    )


def _readiness(records: PackageRecords) -> Envelope:
    return check_release_readiness(records, load_policy(ROOT / "policies" / "alpha.yaml"))


def _assert_document_hold(
    files: list[InputFile], extra: InputFile, kind: DocType, heading: str, package: str = "SWGR-47"
) -> None:
    assert _readiness(_ingest(files, package).records).status is EnvelopeStatus.READY
    ingestion = _ingest([*files, extra], package)
    report = next(file for file in ingestion.files if file.file_name == extra.name)
    assert report.doc_type is kind
    assert report.records == {}
    verdict = _readiness(ingestion.records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert verdict.synthetic_data
    (finding,) = [f for f in verdict.findings if f.code == "R10.document_unread"]
    assert finding.status is RuleStatus.UNRESOLVED
    assert extra.name in finding.detail
    (citation,) = finding.evidence
    assert (citation.doc_id, citation.sha256, citation.page, citation.quote) == (
        report.doc_id,
        sha256(extra.data).hexdigest(),
        1,
        heading,
    )
    assert citation.bbox
    assert verdict.handoff is not None
    assert verdict.handoff.role is Role.DOCUMENT_CONTROLLER
    assert extra.name in verdict.handoff.evidence_needed


def test_newer_po_on_hold_with_unread_revision(north_files: list[InputFile]) -> None:
    newer = InputFile("order-latest.pdf", _order("P02", "On hold", "13/10/2026"))
    _assert_document_hold(north_files, newer, DocType.PURCHASE_ORDER, "PURCHASE ORDER")


def test_cancellation_pdf_with_unread_revision() -> None:
    files = folder_files(ROOT / "data" / "synthetic" / "ALPHA" / "GEN-1", "GEN-1")
    title = "PURCHASE ORDER CANCELLATION"
    cancelled = _pdf(
        title,
        "PO Number: PO-ALPHA-1015",
        "Status: CANCELLED",
        "This notice supersedes all previous orders for GEN-1.",
    )
    _assert_document_hold(
        files, InputFile("cancellation.pdf", cancelled), DocType.PURCHASE_ORDER, title, "GEN-1"
    )


@pytest.mark.parametrize(
    ("title", "kind"),
    [("SHOP DRAWING SUBMITTAL", DocType.SUBMITTAL), ("DOCUMENT TRANSMITTAL", DocType.TRANSMITTAL)],
)
def test_cover_with_no_usable_record(
    north_files: list[InputFile], title: str, kind: DocType
) -> None:
    _assert_document_hold(north_files, InputFile("cover.pdf", _pdf(title)), kind, title)


def test_correspondence_with_no_release_record(north_files: list[InputFile]) -> None:
    email = InputFile(
        "correspondence.eml",
        b"From: buyer@example.test\nTo: supplier@example.test\n"
        b"Subject: Synthetic check-in\n\nThank you for meeting this week.\n",
    )
    ingestion = _ingest([*north_files, email])
    report = next(f for f in ingestion.files if f.file_name == email.name)
    assert report.doc_type is DocType.EMAIL
    assert report.records == {}
    assert _readiness(ingestion.records).status is EnvelopeStatus.READY


def test_unmapped_protective_settings_hold_release(north_files: list[InputFile]) -> None:
    label = "Main protective setting"
    files = [
        north_files[0],
        InputFile("order.pdf", _order(rating=(label, "2000AT"))),
        InputFile("vendor-drawing.pdf", _submittal((label, "1600AT"))),
    ]
    ingestion = _ingest(files)
    verdict = _readiness(ingestion.records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert verdict.synthetic_data
    findings = [f for f in verdict.findings if f.code == "R10.unmapped_rating"]
    assert len(findings) == 2
    reports = {f.file_name: f for f in ingestion.files}
    for name, value in (("order.pdf", "2000AT"), ("vendor-drawing.pdf", "1600AT")):
        report = reports[name]
        (finding,) = [f for f in findings if f.evidence[0].doc_id == report.doc_id]
        assert finding.status is RuleStatus.UNRESOLVED
        assert [citation.quote for citation in finding.evidence] == [label, value]
        assert all(
            e.doc_id == report.doc_id and e.sha256 == report.sha256 and e.page == 1 and e.bbox
            for e in finding.evidence
        )
        assert any(
            h.role is Role.ENGINEER_OF_RECORD and label in h.evidence_needed
            for h in verdict.handoffs
        )
    assert verdict.handoff is not None
    assert verdict.handoff.role is Role.ENGINEER_OF_RECORD


@pytest.mark.parametrize(
    "value", ["3200 A", "3200AF / 2000AT", "65 kAIC", "4.16 kV", "1,500 kVA", "50 Hz"]
)
def test_unmapped_electrical_units_in_the_approved_table_hold_release(
    north_files: list[InputFile], value: str
) -> None:
    label = "Alternate rating"
    files = [
        north_files[0],
        InputFile("order.pdf", _order(rating=(label, value))),
        InputFile("vendor-drawing.pdf", _submittal((label, value))),
    ]
    verdict = _readiness(_ingest(files).records)
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert any(
        f.code == "R10.unmapped_rating" and [e.quote for e in f.evidence] == [label, value]
        for f in verdict.findings
    )


def test_unmapped_label_without_an_electrical_value_is_ignored(
    north_files: list[InputFile],
) -> None:
    label = "Case 480 V reference"
    files = [
        north_files[0],
        InputFile("order.pdf", _order(rating=(label, "Layout B"))),
        InputFile("vendor-drawing.pdf", _submittal((label, "Layout B"))),
    ]
    ingestion = _ingest(files)
    assert any(issue.reason == "unknown_label" for issue in ingestion.issues)
    assert _readiness(ingestion.records).status is EnvelopeStatus.READY


def test_unmapped_rating_on_a_superseded_order_is_ignored(north_files: list[InputFile]) -> None:
    files = [
        north_files[0],
        InputFile("old-order.pdf", _order(rating=("Previous protective setting", "1600AT"))),
        InputFile("order.pdf", _order("1", issue_date="13/10/2026")),
        north_files[2],
    ]
    ingestion = _ingest(files)
    assert any(issue.reason == "unknown_label" for issue in ingestion.issues)
    assert _readiness(ingestion.records).status is EnvelopeStatus.READY


def _assert_contract_hold(
    north_files: list[InputFile],
    document: InputFile,
    quote: str,
    *,
    role: Role = Role.OWNER_REPRESENTATIVE,
    policy: Policy | None = None,
) -> None:
    ingestion = _ingest([*north_files, document])
    report = next(f for f in ingestion.files if f.file_name == document.name)
    verdict = check_release_readiness(
        ingestion.records, policy or load_policy(ROOT / "policies" / "alpha.yaml")
    )
    assert verdict.status is EnvelopeStatus.NEEDS_HUMAN
    assert report.doc_type is DocType.CONTRACT
    assert report.records == {}
    (finding,) = [f for f in verdict.findings if f.code == "R10.release_withheld"]
    assert finding.status is RuleStatus.UNRESOLVED
    assert document.name in finding.detail
    (citation,) = [e for e in finding.evidence if e.quote == quote.removesuffix(".")]
    assert (citation.doc_id, citation.sha256) == (report.doc_id, sha256(document.data).hexdigest())
    if document.name.endswith(".pdf"):
        assert citation.page == 1
        assert citation.bbox
    else:
        assert citation.locator == "body"
    assert verdict.handoff is not None
    assert verdict.handoff.role is role
    assert "written confirmation" in verdict.handoff.evidence_needed.casefold()


def test_contract_with_owner_consent_withheld(north_files: list[InputFile]) -> None:
    quote = "Current Owner consent: WITHHELD pending site acceptance."
    contract = InputFile(
        "hold-contract.pdf",
        _pdf(
            "EXCERPT FROM CONTRACT",
            "Article 9. Order of Precedence.",
            "For SWGR-47, do not release to manufacture until the Owner gives separate",
            f"written consent. {quote}",
        ),
    )
    _assert_contract_hold(north_files, contract, quote)


@pytest.mark.parametrize(
    "quote",
    [
        "Consent to release has been withheld.",
        "This package is not authorised to release.",
        "Release is pending the owner's written consent.",
        "Fabrication remains on hold.",
        "Do not release this equipment until the hold is lifted.",
    ],
)
def test_contract_administration_letter_withholds_release(
    north_files: list[InputFile], quote: str
) -> None:
    letter = InputFile("letter.pdf", _pdf("CONTRACT ADMINISTRATOR LETTER", quote))
    _assert_contract_hold(north_files, letter, quote)


def test_a_release_hold_letter_sent_as_email(north_files: list[InputFile]) -> None:
    quote = "Fabrication remains on hold."
    letter = InputFile(
        "release-hold.eml",
        b"From: owner@example.test\nTo: buyer@example.test\n"
        b"Subject: Release hold notice\n\n" + quote.encode(),
    )
    _assert_contract_hold(north_files, letter, quote)


def test_contract_hold_uses_the_contracts_manager_when_required(
    north_files: list[InputFile],
) -> None:
    policy = load_policy(ROOT / "policies" / "alpha.yaml").model_copy(
        update={"early_release": EarlyReleasePolicy(authorized_roles=[Role.CONTRACTS_MANAGER])}
    )
    quote = "Fabrication remains on hold."
    letter = InputFile("letter.pdf", _pdf("RELEASE HOLD LETTER", quote))
    _assert_contract_hold(north_files, letter, quote, role=Role.CONTRACTS_MANAGER, policy=policy)


def test_a_standing_approval_requirement_is_not_an_active_hold(
    north_files: list[InputFile],
) -> None:
    contract = InputFile(
        "contract.pdf",
        _pdf(
            "EXCERPT FROM CONTRACT",
            "Contractor shall not release any equipment to manufacture until shop drawings",
            "have been approved in writing by the Engineer of Record.",
            "Do not release drawings outside the project team.",
            "Do not hold release if written approval is in force.",
        ),
    )
    ingestion = _ingest([*north_files, contract])
    report = next(f for f in ingestion.files if f.file_name == contract.name)
    assert report.doc_type is DocType.CONTRACT
    assert report.records == {}
    assert _readiness(ingestion.records).status is EnvelopeStatus.READY
