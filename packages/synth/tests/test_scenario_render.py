from __future__ import annotations

import email
import json
from datetime import date, datetime
from email import policy
from pathlib import Path
from typing import Any, cast

import pytest

from releasegate_core.enums import DocType
from releasegate_synth.registry import World
from releasegate_synth.scenario.model import (
    ApprovalMessage,
    PackageScenario,
    ProjectFile,
    ScenarioError,
    ThreadSpec,
    load_project,
)
from releasegate_synth.scenario.render import RenderedSet, render_project, sha256

from .conftest import pdf_text

SCENARIOS = Path(__file__).parent / "scenarios"


@pytest.fixture(scope="module")
def loaded() -> tuple[ProjectFile, list[PackageScenario]]:
    return load_project(SCENARIOS / "project.yaml")


@pytest.fixture(scope="module")
def rendered(world: World, loaded: tuple[ProjectFile, list[PackageScenario]]) -> RenderedSet:
    return render_project(world, *loaded)


def _text(rendered: RenderedSet, path: str) -> str:
    return pdf_text(rendered.file(path).content)


def _body(raw: bytes) -> str:
    message = email.message_from_bytes(raw, policy=policy.default)
    part = message.get_body(preferencelist=("plain",))
    assert part is not None
    return " ".join(str(cast(Any, part).get_content()).split())


def test_the_set_covers_every_document_type(rendered: RenderedSet) -> None:
    types = {f.label.doc_type for f in rendered.files}
    assert types == {
        DocType.CONTRACT,
        DocType.AUTHORITY_MATRIX,
        DocType.SCHEDULE,
        DocType.PD_LOG,
        DocType.PURCHASE_ORDER,
        DocType.TRANSMITTAL,
        DocType.SUBMITTAL,
        DocType.REVIEW_COMMENTS,
        DocType.EMAIL,
        DocType.EARLY_RELEASE,
        DocType.QUOTE,
        DocType.DELEGATION,
        DocType.ADDENDUM,
    }
    paths = [f.path for f in rendered.files]
    assert len(paths) == len(set(paths))
    assert all(f.label.sha256 == sha256(f.content) for f in rendered.files)
    assert all(f.path == f.label.path for f in rendered.files)


def test_folders_by_package(rendered: RenderedSet) -> None:
    folders = {f.path.rsplit("/", 1)[0] for f in rendered.files}
    assert folders == {"ALPHA/project", "ALPHA/SWGR-A", "ALPHA/XFMR-2"}


def test_po_revision_after_approval_changes_the_bus(rendered: RenderedSet) -> None:
    original = _text(rendered, "ALPHA/SWGR-A/PO-ALPHA-1001_rev0.pdf")
    revised = _text(rendered, "ALPHA/SWGR-A/PO-ALPHA-1001_rev1.pdf")
    assert "3200 A" in original
    assert "4000 A" in revised
    label = rendered.file("ALPHA/SWGR-A/PO-ALPHA-1001_rev1.pdf").label
    assert label.facts["attribute.main_bus_ampacity"] == "4000 A"
    assert label.facts["revision"] == "1"


def test_reviewed_submittals_carry_their_stamp(rendered: RenderedSet) -> None:
    text = _text(rendered, "ALPHA/SWGR-A/262300-003_RevB_reviewed.pdf")
    assert "APPROVED AS NOTED" in text or "MAKE CORRECTIONS NOTED" in text
    assert "3200 A" in text
    label = rendered.file("ALPHA/SWGR-A/262300-003_RevB_reviewed.pdf").label
    assert label.facts["disposition"] == "approved_as_noted"
    assert label.facts["stamp_revision"] == "B"
    back = _text(rendered, "ALPHA/SWGR-A/RT-SWGR-A-B.pdf")
    assert "Review comments attached." in back


def test_comment_sheets_list_the_notes(rendered: RenderedSet) -> None:
    text = _text(rendered, "ALPHA/SWGR-A/262300-003_RevB_comments.pdf")
    assert "Coordinate the bus duct entry location" in text
    facts = rendered.file("ALPHA/SWGR-A/262300-003_RevB_comments.pdf").label.facts
    assert facts["note.1.category"] == "coordination"
    assert facts["note.2.sheet"] == ""


def test_threads_quote_attach_and_close(rendered: RenderedSet) -> None:
    first = email.message_from_bytes(
        rendered.file("ALPHA/SWGR-A/swgr-a-comment-1-1.eml").content, policy=policy.default
    )
    assert [a.get_filename() for a in first.iter_attachments()] == ["262300-003_RevB_reviewed.pdf"]
    closure = rendered.file("ALPHA/SWGR-A/swgr-a-comment-1-2.eml")
    body = _body(closure.content)
    assert "can be considered resolved" in body
    assert "> Please see the revised room layout" in body
    assert closure.label.facts["closes"] == "yes"
    assert closure.label.facts["sent"] == "2026-08-12T11:05:00+05:30"


def test_early_release_email_is_typed_and_dated(rendered: RenderedSet) -> None:
    release = rendered.file("ALPHA/XFMR-2/xfmr-2-early-release-1.eml")
    assert release.label.doc_type is DocType.EARLY_RELEASE
    body = _body(release.content)
    assert "core and coil only" in body
    assert "1 Sep 2026" in body
    assert "15 Oct 2026" in body


def test_degraded_copies_lose_the_text_layer(rendered: RenderedSet) -> None:
    scan = rendered.file("ALPHA/XFMR-2/261219-001_RevA_reviewed_scanned.pdf")
    assert scan.label.copy_kind == "flatbed-severe"
    assert scan.label.expected_reading == "needs_human"
    assert scan.label.doc_id == "submittal-a"
    assert pdf_text(scan.content).strip() == ""
    photo = rendered.file("ALPHA/SWGR-A/262300-003_RevB_reviewed_photo.jpg")
    assert photo.content[:3] == b"\xff\xd8\xff"
    assert photo.label.expected_reading == "readable"


def test_duplicates_are_byte_identical_and_labelled(rendered: RenderedSet) -> None:
    copy = rendered.file("ALPHA/SWGR-A/scan_0042.pdf")
    original = rendered.file("ALPHA/SWGR-A/PO-ALPHA-1001_rev1.pdf")
    assert copy.content == original.content
    assert copy.label.duplicate_of == original.path


def test_quote_delegation_and_addendum_facts(rendered: RenderedSet) -> None:
    quote = rendered.file("ALPHA/XFMR-2/Q-7731.pdf").label.facts
    assert quote["lead_time_basis"] == "unstated"
    assert quote["transit_days"] == ""
    delegation = rendered.file("ALPHA/XFMR-2/DEL-ENG-004.pdf").label.facts
    assert delegation["valid_to"] == "2026-07-20"
    assert rendered.file("ALPHA/XFMR-2/DEL-ENG-004.eml").label.doc_type is DocType.DELEGATION
    addendum = rendered.file("ALPHA/XFMR-2/Addendum_02_XFMR-2.pdf")
    assert addendum.label.facts["attribute.impedance"] == "6.5% Z"
    assert "6.5% Z" in pdf_text(addendum.content)


def test_project_documents_cover_both_packages(rendered: RenderedSet) -> None:
    xer = rendered.file("ALPHA/project/ALPHA_schedule.xer").content.decode("cp1252")
    assert "SWGR-A-ROS" in xer
    assert "XFMR-2-ROS" in xer
    facts = rendered.file("ALPHA/project/ALPHA_schedule.xer").label.facts
    assert facts["ros.XFMR-2"] == date(2027, 3, 1).isoformat()
    contract = _text(rendered, "ALPHA/project/ALPHA-GC-001_excerpt.pdf")
    assert "52.236-21" in contract


def test_labels_hold_no_release_decision(rendered: RenderedSet) -> None:
    dumped = json.dumps(rendered.labels.model_dump(mode="json", by_alias=True))
    for word in ("verdict", "decision", "ready", "blocked", 'needs_human"'):
        assert word not in dumped.replace('"expected_reading": "needs_human"', "")


def test_rendering_is_deterministic(
    world: World, loaded: tuple[ProjectFile, list[PackageScenario]], rendered: RenderedSet
) -> None:
    again = render_project(world, *loaded)
    assert [(f.path, f.content) for f in again.files] == [
        (f.path, f.content) for f in rendered.files
    ]


def test_unknown_people_and_documents_are_errors(
    world: World, loaded: tuple[ProjectFile, list[PackageScenario]]
) -> None:
    project, packages = loaded
    swgr = packages[0]
    bad_signer = swgr.model_copy(
        update={
            "purchase_order": swgr.purchase_order.model_copy(
                update={"signer": "engineer.engineer_of_record.3"}
            )
        }
    )
    with pytest.raises(ScenarioError, match="engineer_of_record"):
        render_project(world, project, [bad_signer])
    bad_duplicate = swgr.model_copy(
        update={"duplicates": [swgr.duplicates[0].model_copy(update={"of": "po-rev7"})]}
    )
    with pytest.raises(ScenarioError, match="po-rev7"):
        render_project(world, project, [bad_duplicate])


def test_owner_furnished_packages_have_owner_pos_and_approvals(
    world: World, loaded: tuple[ProjectFile, list[PackageScenario]]
) -> None:
    project, packages = loaded
    xfmr = packages[1]
    approval = ApprovalMessage(
        kind="approval",
        sent=datetime(2026, 7, 22, 10, 0),
        sender="owner.owner_representative",
        to=["contractor.project_engineer"],
        revision="A",
        variant=1,
    )
    ofci = xfmr.model_copy(
        update={
            "package": xfmr.package.model_copy(update={"ofci": True}),
            "purchase_order": xfmr.purchase_order.model_copy(
                update={"buyer": "owner.project_manager", "signer": "owner.project_manager"}
            ),
            "threads": [
                ThreadSpec(id="owner-ok", subject="XFMR-2 owner approval", messages=[approval])
            ],
        }
    )
    rendered = render_project(world, project, [ofci])
    owner = world.organization(world.project("ALPHA").owner_id)
    po = pdf_text(rendered.file("ALPHA/XFMR-2/PO-ALPHA-1007_rev0.pdf").content)
    assert owner.name.upper() in po.upper()
    mail = rendered.file("ALPHA/XFMR-2/owner-ok-1.eml")
    assert mail.label.facts["kind"] == "approval"
    assert "26 12 19-001" in _body(mail.content)
