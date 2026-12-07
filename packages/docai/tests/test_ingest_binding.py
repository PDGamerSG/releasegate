"""Synthetic judge probes for package binding and conflicting document copies."""

from __future__ import annotations

from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas

from releasegate_core.enums import EnvelopeStatus
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import InputFile
from releasegate_worker.assess import PackageAssessment, assess_package

from .conftest import ROOT

AS_OF = datetime(2026, 12, 7, 12, tzinfo=UTC)


def _pdf(title: str, *groups: list[tuple[str, str]] | str) -> bytes:
    output = BytesIO()
    canvas = Canvas(output, pagesize=(720, 950))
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
    canvas.drawString(60, 45, "SYNTHETIC TEST DOCUMENT")
    canvas.save()
    return output.getvalue()


def _order(
    tag: str = "SWGR-47", *, status: str = "Executed", trip: str = "2000AT", revision: str = "0"
) -> bytes:
    return _pdf(
        "PURCHASE ORDER",
        [
            ("PO Number", "NA-74008"),
            ("Revision", revision),
            ("Issue date", "21/07/2026"),
            ("Status", status),
            ("Package", f"{tag} - North annex switchgear"),
            ("Order total", "USD 520,000"),
        ],
        [
            ("Attribute", "Requirement"),
            ("System voltage", "0.48 kV"),
            ("Main bus ampacity", "2.5 kA"),
            ("Main breaker trip", trip),
        ],
        "Authorized signature: /s/ Evan Alder",
    )


def _submittal(tag: str = "SWGR-47") -> bytes:
    return _pdf(
        "SHOP DRAWING SUBMITTAL",
        [
            ("Submittal No.", "26 23 00-074"),
            ("Revision", "C"),
            ("Date", "6 Aug 2026"),
            ("Equipment", f"{tag} - North annex switchgear"),
            ("Reference PO", "NA-74008"),
        ],
        [
            ("Rating", "Value"),
            ("System voltage", "480 V"),
            ("Main bus ampacity", "2,500 A"),
            ("Main breaker trip", "2000AT"),
        ],
        "SHOP DRAWING REVIEW",
        "[X] NO EXCEPTIONS TAKEN",
        "[ ] REJECTED",
        "Reviewed by: Isha Alder",
        "Role: Engineer of Record",
        "Date: 17 Aug 2026",
        "Submittal No. 26 23 00-074 Rev C",
    )


def _authority() -> InputFile:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Authority matrix"
    sheet.append(
        [
            "Name",
            "Role",
            "Package types",
            "Approve submittals",
            "Effective from",
            "Effective to",
            "Value limit USD",
        ]
    )
    sheet.append(
        [
            "Isha Alder",
            "Engineer of Record",
            "Switchgear",
            "Yes",
            date(2026, 1, 1),
            date(2027, 12, 31),
            "No limit",
        ]
    )
    output = BytesIO()
    book.save(output)
    return InputFile("authority.xlsx", output.getvalue())


@pytest.fixture
def synthetic_policy(tmp_path: Path) -> Path:
    policy = (
        (ROOT / "policies" / "alpha.yaml")
        .read_text()
        .replace("project_id: ALPHA", "project_id: NORTH")
    )
    path = tmp_path / "north.yaml"
    path.write_text(policy)
    return path


def _assess(policy_path: Path, *files: InputFile, package_id: str = "SWGR-47") -> PackageAssessment:
    return assess_package(
        [*files, _authority()],
        project_id="NORTH",
        package_id=package_id,
        as_of=AS_OF,
        policy=load_policy(policy_path),
        synthetic_data=True,
    )


@pytest.mark.parametrize("tag", ["SWGR-470", "SWGR-4"])
def test_neighboring_package_records_do_not_bind(synthetic_policy: Path, tag: str) -> None:
    outcome = _assess(
        synthetic_policy,
        InputFile("order.pdf", _order(tag)),
        InputFile("drawing.pdf", _submittal(tag)),
    )
    assert outcome.decision in {EnvelopeStatus.NEEDS_HUMAN, EnvelopeStatus.BLOCKED}
    assert outcome.readiness.handoff is not None
    assert outcome.records is not None
    assert outcome.records.po_revisions == []
    assert outcome.records.submittal_revisions == []
    assert {i.doc_id for i in outcome.issues if i.reason == "other_package"} == {
        f.doc_id for f in outcome.files if f.file_name in {"order.pdf", "drawing.pdf"}
    }


def test_untagged_documents_keep_their_records(synthetic_policy: Path) -> None:
    outcome = _assess(
        synthetic_policy,
        InputFile("order.pdf", _order("")),
        InputFile("drawing.pdf", _submittal("")),
    )
    assert outcome.decision is EnvelopeStatus.READY
    assert outcome.records is not None
    (order,) = outcome.records.po_revisions
    (drawing,) = outcome.records.submittal_revisions
    assert order.package_tag is None
    assert drawing.package_tag is None


def test_untagged_later_po_still_controls(synthetic_policy: Path) -> None:
    outcome = _assess(
        synthetic_policy,
        InputFile("order.pdf", _order()),
        InputFile("order-revision-1.pdf", _order("", revision="1", status="On hold")),
        InputFile("drawing.pdf", _submittal()),
    )
    assert outcome.decision is EnvelopeStatus.BLOCKED
    assert outcome.readiness.handoff is not None
    assert outcome.records is not None
    assert [r.revision.value for r in outcome.records.po_revisions] == ["0", "1"]
    assert outcome.records.po_revisions[1].package_tag is None
    order_doc = next(f.doc_id for f in outcome.files if f.file_name == "order-revision-1.pdf")
    assert any(
        f.status == "fail" and f.rule == "R1" and any(e.doc_id == order_doc for e in f.evidence)
        for f in outcome.readiness.findings
    )


@pytest.mark.parametrize(
    ("package_id", "binds"),
    [
        ("swgr - 47", True),
        ("SWGR\N{EN DASH}47", True),
        ("SWGR_47", False),
    ],
)
def test_only_canonical_tag_variations_bind(
    synthetic_policy: Path, package_id: str, binds: bool
) -> None:
    outcome = _assess(
        synthetic_policy,
        InputFile("order.pdf", _order()),
        InputFile("drawing.pdf", _submittal()),
        package_id=package_id,
    )
    assert outcome.records is not None
    assert bool(outcome.records.po_revisions) == binds
    assert bool(outcome.records.submittal_revisions) == binds
    assert (outcome.decision is EnvelopeStatus.READY) == binds
