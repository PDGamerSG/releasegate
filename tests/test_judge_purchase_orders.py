"""Regression cases from the synthetic North Annex judge probes."""

from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook
from reportlab.pdfgen.canvas import Canvas

from releasegate_core.enums import EnvelopeStatus, PackageType, Role
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import InputFile, as_of_moment
from releasegate_worker.assess import PackageAssessment, assess_package


def _pdf(path: Path, title: str, *groups: list[tuple[str, str]] | str) -> None:
    canvas = Canvas(str(path), pagesize=(720, 950))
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
    canvas.save()


_ATTRIBUTES = [
    ("System voltage", "480 V"),
    ("Main bus ampacity", "2500 A"),
    ("Main breaker trip", "2000AT"),
]


@pytest.fixture
def annex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("RG_LLM_MODE", "replay")
    _pdf(
        tmp_path / "vendor-drawing.pdf",
        "SHOP DRAWING SUBMITTAL",
        [
            ("Submittal No.", "26 23 00-074"),
            ("Revision", "C"),
            ("Date", "6 Aug 2026"),
            ("Equipment", "SWGR-47 - synthetic North annex switchgear"),
            ("Reference PO", "NA-74008"),
        ],
        [("Rating", "Value"), *_ATTRIBUTES],
        "SHOP DRAWING REVIEW",
        "[X] NO EXCEPTIONS TAKEN",
        "[ ] REJECTED",
        "Reviewed by: Isha Alder",
        "Role: Engineer of Record",
        "Date: 17 Aug 2026",
        "Submittal No. 26 23 00-074 Rev C",
    )
    _pdf(
        tmp_path / "supplier.pdf",
        "QUOTATION",
        [
            ("Quote No.", "NQ-9447"),
            ("Date", "29 Jul 2026"),
            ("Equipment", "SWGR-47 - synthetic North annex switchgear"),
            ("Valid until", "2027-10-30"),
            ("Lead time", "10-14 calendar weeks after release to manufacture"),
            ("Transit time", "10 calendar days"),
        ],
    )
    workbook = Workbook()
    sheet = workbook.active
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
    workbook.save(tmp_path / "authority.xlsx")
    return tmp_path


def _order(
    path: Path,
    *,
    revision: str = "0",
    issue_date: str | None = "21/07/2026",
    status: str = "Executed",
    signatures: tuple[str, ...] = ("Authorized signature: /s/ Evan Alder",),
) -> None:
    header = [("PO Number", "NA-74008"), ("Revision", revision)]
    if issue_date is not None:
        header.append(("Issue date", issue_date))
    _pdf(
        path,
        "PURCHASE ORDER",
        [
            *header,
            ("Status", status),
            ("Package", "SWGR-47 - synthetic North annex"),
            ("Order total", "USD 520,000"),
        ],
        [("Attribute", "Requirement"), *_ATTRIBUTES],
        *signatures,
    )


def _assess(folder: Path) -> PackageAssessment:
    policy = load_policy(Path("policies/alpha.yaml"))
    return assess_package(
        [InputFile(p.name, p.read_bytes()) for p in sorted(folder.iterdir())],
        project_id=policy.project_id,
        package_id="SWGR-47",
        package_type=PackageType.SWITCHGEAR,
        policy=policy,
        as_of=as_of_moment(date(2026, 12, 7)),
        synthetic_data=True,
    )


def test_pending_supplier_countersignature_blocks_and_cannot_confirm_price(annex: Path) -> None:
    pending = "Supplier countersignature: pending"
    _order(
        annex / "order.pdf",
        status="Issued",
        signatures=("Authorized signature: /s/ Evan Alder", pending),
    )
    result = _assess(annex)
    assert result.decision is EnvelopeStatus.BLOCKED
    finding = next(f for f in result.readiness.findings if f.code == "R1.latest_unsigned")
    assert any(e.quote == pending and e.page == 1 and e.bbox for e in finding.evidence)
    assert any(
        h.rule == "R1" and h.role is Role.BUYER and "supplier" in h.evidence_needed.lower()
        for h in result.readiness.handoffs
    )
    assert result.records is not None
    assert result.records.commercial is None
    (record,) = result.records.po_revisions
    assert record.supplier_signature is not None
    assert record.supplier_signature.value is False


@pytest.mark.parametrize(
    "wording", ["Supplier signature: not signed", "Awaiting supplier countersignature"]
)
def test_explicitly_unsigned_supplier_blocks(annex: Path, wording: str) -> None:
    _order(
        annex / "order.pdf",
        status="Issued",
        signatures=("Buyer signature: /s/ Evan Alder", wording),
    )
    result = _assess(annex)
    assert result.decision is EnvelopeStatus.BLOCKED
    assert result.records is not None
    (record,) = result.records.po_revisions
    assert record.buyer_signature is not None
    assert record.buyer_signature.value
    assert record.supplier_signature is not None
    assert not record.supplier_signature.value


def test_only_one_labelled_signature_leaves_execution_unknown(annex: Path) -> None:
    _order(annex / "order.pdf", status="Issued", signatures=("Buyer signature: /s/ Evan Alder",))
    result = _assess(annex)
    assert result.records is not None
    assert result.records.commercial is None
    finding = next(f for f in result.readiness.findings if f.code == "R1.execution_unknown")
    assert any(e.quote == "Buyer signature: /s/ Evan Alder" for e in finding.evidence)


@pytest.mark.parametrize("bilateral", [True, False])
def test_r1_names_the_source_of_execution(annex: Path, bilateral: bool) -> None:
    buyer = "Buyer signature: /s/ Evan Alder"
    supplier = "Supplier signature: /s/ Taylor Example"
    if bilateral:
        _order(annex / "order.pdf", status="Issued", signatures=(buyer, supplier))
        expected = {buyer, supplier}
        description = "buyer and supplier signatures"
    else:
        _order(annex / "order.pdf")
        expected = {"Executed"}
        description = "execution status"
    result = _assess(annex)
    assert result.decision is EnvelopeStatus.READY
    finding = next(f for f in result.readiness.findings if f.code == "R1.latest_executed")
    assert description in finding.detail.lower()
    assert expected <= {e.quote for e in finding.evidence if e.page == 1 and e.bbox}
