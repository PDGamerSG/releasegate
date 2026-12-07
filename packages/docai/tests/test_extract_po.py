"""Purchase order extraction on both synthetic layouts, whole revision series and forms
the generator never made.

Generator labels (``data/labels``) give the printed facts of each committed PO. Tests may
read them; product code never does (``tests/test_product_boundaries.py``).
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from releasegate_core.enums import ExtractionMethod, PackageType, Role
from releasegate_core.records import Grounded, PoRevision, PoStatus
from releasegate_docai.extract.po import extract_purchase_order, read_purchase_order
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.pages import read_pdf
from releasegate_synth.documents.po import (
    AttributeValue,
    POLayout,
    POLine,
    POStatus,
    PurchaseOrder,
    RevisionEntry,
)
from releasegate_synth.documents.po_render import render_po
from releasegate_synth.documents.po_series import RevisionChange, revision_series
from releasegate_synth.presets import PACKAGE_TITLES, preset
from releasegate_synth.registry import World
from releasegate_synth.world import generate_world

from .conftest import DATA, ROOT, text_pdf

DEV_AND_CALIBRATION = ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON")


def _native_pos(project: str) -> list[tuple[dict[str, Any], str]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text("utf-8"))
    return [
        (doc, scenario["package_tag"])
        for scenario in labels["scenarios"]
        for doc in scenario["documents"]
        if doc["doc_type"] == "purchase_order" and doc["copy_kind"] == "native"
    ]


def _read(data: bytes, **kwargs: Any) -> Any:
    return read_purchase_order(
        data, doc_id="doc_po", sha256=hashlib.sha256(data).hexdigest(), **kwargs
    )


def _grounded_values(record: PoRevision) -> list[Grounded[Any]]:
    values: list[Grounded[Any]] = [
        v
        for v in (
            record.po_number,
            record.revision,
            record.revision_date,
            record.executed,
            record.buyer_signature,
            record.supplier_signature,
            record.status,
            record.supersedes,
            record.change_summary,
            record.supplier_name,
            record.package_tag,
            record.total_value,
        )
        if v is not None
    ]
    values += list(record.attributes.values())
    for line in record.lines:
        values += [v for v in (line.description, line.quantity) if v is not None]
    return values


@pytest.mark.parametrize("project", DEV_AND_CALIBRATION)
def test_native_pos_match_their_printed_facts(project: str) -> None:
    right = wrong = 0
    for doc, package_tag in _native_pos(project):
        data = (DATA / doc["path"]).read_bytes()
        result = _read(data)
        record = result.record
        assert record is not None, doc["path"]
        facts = doc["facts"]
        got = {
            "po_number": record.po_number.value,
            "revision": record.revision.value,
            "issued": record.revision_date.value.isoformat() if record.revision_date else None,
            "status": "executed"
            if record.executed
            and record.executed.value
            and record.status
            and record.status.value is PoStatus.ACTIVE
            else None,
            "package": record.package_tag.value if record.package_tag else None,
        }
        expected = {
            "po_number": facts["po_number"],
            "revision": facts["revision"],
            "issued": facts["issued"],
            "status": facts["status"],
            "package": package_tag,
        }
        for key, value in facts.items():
            if key.startswith("attribute."):
                attribute = record.attributes.get(key.removeprefix("attribute."))
                got[key] = attribute.value if attribute else None
                expected[key] = value
        for key, value in expected.items():
            if got[key] == value:
                right += 1
            else:
                wrong += 1
        assert result.issues == [], (doc["path"], result.issues)
    assert right / (right + wrong) >= 0.98
    assert wrong == 0


def test_every_kept_value_is_printed_where_it_is_cited() -> None:
    for doc, _ in _native_pos("ALPHA") + _native_pos("BETA"):
        data = (DATA / doc["path"]).read_bytes()
        pages = read_pdf(data)
        record = _read(data).record
        assert record is not None
        for value in _grounded_values(record):
            assert value.evidence.doc_id == "doc_po"
            assert value.evidence.bbox is not None
            assert is_grounded_in(value.evidence, pages), value.evidence.quote


def test_layout_a_po_reads_header_lines_and_totals() -> None:
    data = (DATA / "ALPHA/SWGR-A/PO-ALPHA-1001_rev3.pdf").read_bytes()
    result = _read(data)
    record = result.record
    assert record is not None
    assert result.package_type is PackageType.SWITCHGEAR
    assert record.revision_date is not None
    assert record.revision_date.value == date(2026, 10, 19)
    assert record.change_summary is not None
    assert record.change_summary.value.startswith("Main bus and main breaker increased")
    assert record.supplier_name is not None
    assert record.supplier_name.value == "Thornbury Cross Energy Apparatus"
    assert record.total_value is not None
    assert (record.total_value.value, record.total_value.unit) == (Decimal("1268500.00"), "USD")
    assert record.total_value.evidence.quote == "USD 1,268,500.00"
    assert [(line.line_number, line.quantity and line.quantity.unit) for line in record.lines] == [
        (1, "EA"),
        (2, "LS"),
    ]
    assert record.attributes["main_bus_ampacity"].value == "4000 A"


def test_layout_b_amendment_reads_zero_padded_revision_and_shared_labels() -> None:
    data = next((DATA / "BETA").glob("*/PO-BETA-2001_rev0.pdf")).read_bytes()
    record = _read(data).record
    assert record is not None
    assert record.revision.value == "0"
    assert record.revision.evidence.quote == "00"
    assert record.revision_date is not None
    assert record.revision_date.evidence.quote == "May 26, 2026"
    assert record.executed is not None
    assert record.executed.value is True
    # "Main circuit breaker: 3000AF / 2500AT" names two attributes under one label.
    assert record.attributes["main_breaker_frame"].value == "3000AF"
    assert record.attributes["main_breaker_trip"].value == "2500AT"
    assert [line.line_number for line in record.lines] == [1, 2]
    assert record.lines[0].quantity is not None
    assert (record.lines[0].quantity.value, record.lines[0].quantity.unit) == ("1", "EA")


@pytest.fixture(scope="module")
def world() -> World:
    return generate_world()


def _order(world: World, package_type: PackageType = PackageType.SWITCHGEAR) -> PurchaseOrder:
    project = world.project("ALPHA")
    contractor = world.organization(project.contractor_id)
    vendor = world.manufacturers()[0]
    issued = date(2026, 6, 1)
    return PurchaseOrder(
        po_number="PO-ALPHA-1001",
        revision=0,
        issued=issued,
        project_code=project.code,
        project_name=project.name,
        site=project.site,
        buyer_org=contractor,
        buyer=world.people_at(contractor.id, Role.BUYER)[0],
        vendor=vendor,
        vendor_contact=world.people_at(vendor.id)[0],
        package_tag="SWGR-A",
        package_type=package_type,
        package_title=PACKAGE_TITLES[package_type],
        lines=[
            POLine(
                line=1,
                description=PACKAGE_TITLES[package_type],
                quantity=Decimal(1),
                unit_price=Decimal(1250000),
            )
        ],
        attributes=[AttributeValue(key=k, value=v) for k, v in preset(package_type).items()],
        status=POStatus.EXECUTED,
        history=[
            RevisionEntry(
                revision=0, issued=issued, description="Original issue", status=POStatus.EXECUTED
            )
        ],
        signed_by=world.people_at(contractor.id, Role.PROCUREMENT_MANAGER)[0],
        signed_on=issued,
        required_on_site=date(2027, 3, 15),
    )


def _series(world: World) -> list[PurchaseOrder]:
    return revision_series(
        _order(world),
        [
            RevisionChange(
                issued=date(2026, 7, 6),
                description="Main bus ampacity increase",
                set_attributes={"main_bus_ampacity": "5000 A", "main_breaker_frame": "5000AF"},
            ),
            RevisionChange(
                issued=date(2026, 7, 20),
                description="Interrupting rating increase (issued for review)",
                set_attributes={"interrupting_rating": "100 kAIC"},
                status=POStatus.UNSIGNED,
            ),
            RevisionChange(
                issued=date(2026, 8, 3),
                description="Order placed on hold",
                status=POStatus.ON_HOLD,
                status_reason="Owner reviewing utility service size",
            ),
            RevisionChange(
                issued=date(2026, 8, 17),
                description="Hold released; spare parts deleted",
                remove_attributes=frozenset({"spare_parts"}),
            ),
            RevisionChange(
                issued=date(2026, 9, 1),
                description="Order cancelled",
                status=POStatus.CANCELLED,
                status_reason="Package re-bid under a new order",
            ),
        ],
    )


EXPECTED_SERIES = [
    # revision, status, executed
    ("0", PoStatus.ACTIVE, True),
    ("1", PoStatus.ACTIVE, True),
    ("2", PoStatus.ACTIVE, False),
    ("3", PoStatus.ON_HOLD, None),
    ("4", PoStatus.ACTIVE, True),
    ("5", PoStatus.CANCELLED, None),
]


@pytest.mark.parametrize("layout", [POLayout.A, POLayout.B])
def test_a_whole_revision_series_reads_status_execution_and_changes(
    world: World, layout: POLayout
) -> None:
    for order, (revision, status, executed) in zip(_series(world), EXPECTED_SERIES, strict=True):
        result = _read(render_po(order, layout), package_type=PackageType.SWITCHGEAR)
        record = result.record
        assert record is not None
        assert record.revision.value == revision
        assert record.revision_date is not None
        assert record.revision_date.value == order.issued
        assert record.status is not None, (layout, revision, result.issues)
        assert record.status.value is status
        assert (record.executed.value if record.executed else None) is executed
        assert record.change_summary is not None
        assert record.change_summary.value == order.history[-1].description
        printed = {a.key: a.value for a in order.attributes}
        assert {k: v.value for k, v in record.attributes.items()} == printed
        assert [(i.field, i.reason) for i in result.issues] == (
            [("executed", "missing")] if executed is None else []
        )


def test_a_plain_text_po_from_an_unknown_form_is_read_by_its_labels() -> None:
    data = text_pdf(
        [
            "Sample Buyer Ltd (synthetic)",
            "Purchase Order No. 4500012345",
            "Rev. 2",
            "Date issued: 16 Mar 2026",
            "Status: On hold",
            "Supersedes revision 1",
            "Authorized signature: /s/ Pat Example",
        ]
    )
    result = _read(data)
    record = result.record
    assert record is not None
    assert record.po_number.value == "4500012345"
    assert record.revision.value == "2"
    assert record.revision_date is not None
    assert record.revision_date.value == date(2026, 3, 16)
    assert record.status is not None
    assert record.status.value is PoStatus.ON_HOLD
    assert record.executed is None
    assert record.supersedes is not None
    assert record.supersedes.value == "1"
    assert record.attributes == {}
    assert {i.reason for i in result.issues} >= {"no_catalog"}


def test_signals_that_disagree_leave_execution_unknown() -> None:
    data = text_pdf(
        [
            "PO Number: PO-X-7",
            "Revision: 1",
            "Status: Executed",
            "Authorized signature: ____________ (not signed)",
        ]
    )
    result = _read(data)
    record = result.record
    assert record is not None
    assert record.executed is None
    assert ("executed", "conflicting") in {(i.field, i.reason) for i in result.issues}


@pytest.mark.parametrize("ocr", [False, True], ids=["text-layer", "ocr"])
def test_executed_status_with_trailing_punctuation_cites_current_amendment(ocr: bool) -> None:
    data = text_pdf(
        [
            "Synthetic Purchase Order",
            "Order No. PO-X-7 Amendment No. 01 Dated July 16, 2026",
            "AMENDMENT RECORD",
            "Amendment 00 March 26, 2026 Original issue Executed",
            "Amendment 01 July 16, 2026 ; Transformer rating increased - Executed .",
            "Buyer signature: /s/ Pat Example",
        ]
    )
    [page] = read_pdf(data)
    [status_word] = [w for w in page.lines()[4] if w.text == "Executed"]
    if ocr:
        page = page.model_copy(
            update={
                "source": "ocr",
                "words": [
                    word.model_copy(update={"confidence": 0.91 if word == status_word else 0.65})
                    for word in page.words
                ],
            }
        )
    sha = hashlib.sha256(data).hexdigest()
    result = extract_purchase_order([page], doc_id="synthetic-po", sha256=sha, tables=[])
    assert result.record is not None
    execution = result.record.execution
    assert execution is not None
    assert execution.value is True
    assert execution.confidence == (0.91 if ocr else 1.0)
    assert execution.evidence.quote == "Executed"
    assert execution.evidence.page == 1
    assert execution.evidence.sha256 == sha
    assert execution.evidence.bbox == status_word.bbox
    assert execution.evidence.method is (
        ExtractionMethod.OCR if ocr else ExtractionMethod.NATIVE_TEXT
    )
    assert is_grounded_in(execution.evidence, [page])


def test_execution_mentioned_in_an_amendment_description_is_not_a_status() -> None:
    data = text_pdf(
        [
            "Synthetic Purchase Order",
            "Order No. PO-X-7 Amendment No. 01 Dated July 16, 2026",
            "AMENDMENT RECORD",
            "Amendment 00 March 26, 2026 Original issue Executed",
            "Amendment 01 July 16, 2026 Rating can change once this amendment is executed.",
            "Buyer signature: /s/ Pat Example",
        ]
    )
    result = _read(data)
    assert result.record is not None
    assert result.record.execution is None


def test_two_different_revisions_leave_no_record() -> None:
    data = text_pdf(["PO Number: PO-X-7", "Revision: 1", "Rev. 2"])
    result = _read(data)
    assert result.record is None
    assert ("revision", "conflicting") in {(i.field, i.reason) for i in result.issues}


def test_a_page_without_a_po_number_gives_no_record() -> None:
    result = _read(text_pdf(["Transmittal T-0171", "Revision: 1"]))
    assert result.record is None
    assert ("po_number", "missing") in {(i.field, i.reason) for i in result.issues}


def test_an_ambiguous_date_is_not_read() -> None:
    data = text_pdf(["PO Number: PO-X-7", "Revision: 0", "Date issued: 03/04/2026"])
    record = _read(data).record
    assert record is not None
    assert record.revision_date is None
