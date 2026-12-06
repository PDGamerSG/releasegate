"""Native submittal, transmittal and review-stamp extraction."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

import pytest

from releasegate_core.enums import Disposition
from releasegate_core.records import Grounded, Stamp, SubmittalRevision, Transmittal
from releasegate_docai.extract.stamp import extract_stamp, read_stamp
from releasegate_docai.extract.submittal import inline_po, read_submittal
from releasegate_docai.extract.transmittal import read_transmittal
from releasegate_docai.grounding import is_grounded_in
from releasegate_docai.pages import read_pdf

from .conftest import DATA, ROOT

DEV_AND_CALIBRATION = ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON")


def _documents(project: str, doc_type: str) -> list[dict[str, Any]]:
    labels = json.loads((ROOT / "data" / "labels" / f"{project}.json").read_text("utf-8"))
    return [
        document
        for scenario in labels["scenarios"]
        for document in scenario["documents"]
        if document["doc_type"] == doc_type and document["copy_kind"] == "native"
    ]


def _read(function: Any, path: str) -> Any:
    data = (DATA / path).read_bytes()
    return function(data, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())


def _grounded_submittal(record: SubmittalRevision) -> list[Grounded[Any]]:
    return [
        value
        for value in (
            record.submittal_number,
            record.revision,
            record.revision_date,
            record.title,
            record.spec_section,
            record.package_tag,
        )
        if value is not None
    ] + list(record.attributes.values())


def _grounded_stamp(record: Stamp) -> list[Grounded[Any]]:
    return [
        value
        for value in (
            record.submittal_number,
            record.applies_to_revision,
            record.disposition,
            record.reviewer_name,
            record.reviewer_role,
            record.stamp_date,
        )
        if value is not None
    ]


def _grounded_transmittal(record: Transmittal) -> list[Grounded[Any]]:
    return [
        value
        for value in (
            record.transmittal_number,
            record.transmittal_date,
            record.submittal_number,
            record.revision,
            record.disposition,
            record.sender,
            record.recipient,
        )
        if value is not None
    ]


@pytest.mark.parametrize("project", DEV_AND_CALIBRATION)
def test_native_submittals_match_printed_facts(project: str) -> None:
    right = wrong = 0
    for document in _documents(project, "submittal"):
        data = (DATA / document["path"]).read_bytes()
        result = read_submittal(data, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())
        record = result.record
        assert record is not None, document["path"]
        facts = document["facts"]
        got = {
            "submittal_number": record.submittal_number.value,
            "revision": record.revision.value,
            "issued": record.revision_date.value.isoformat() if record.revision_date else None,
            "po_number": result.po_number.value if result.po_number else None,
        }
        expected = {
            "submittal_number": facts["submittal_number"],
            "revision": facts["revision"],
            "issued": facts["issued"],
            "po_number": facts["po_number"],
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
        assert result.issues == [], (document["path"], result.issues)
    assert wrong == 0
    assert right / (right + wrong) >= 0.98


def test_every_submittal_value_and_stamp_is_grounded() -> None:
    for project in ("ALPHA", "BETA", "GAMMA"):
        for document in _documents(project, "submittal"):
            data = (DATA / document["path"]).read_bytes()
            pages = read_pdf(data)
            sha256 = hashlib.sha256(data).hexdigest()
            result = read_submittal(data, doc_id="doc_x", sha256=sha256)
            assert result.record is not None
            for value in _grounded_submittal(result.record):
                assert value.evidence.doc_id == "doc_x"
                assert is_grounded_in(value.evidence, pages), value.evidence.quote
            if "disposition" in document["facts"]:
                stamp = read_stamp(data, doc_id="doc_x", sha256=sha256)
                assert stamp.record is not None
                for value in _grounded_stamp(stamp.record):
                    assert is_grounded_in(value.evidence, pages), value.evidence.quote


@pytest.mark.parametrize("project", DEV_AND_CALIBRATION)
def test_native_stamps_match_every_disposition(project: str) -> None:
    for document in _documents(project, "submittal"):
        facts = document["facts"]
        if "disposition" not in facts:
            continue
        result = _read(read_stamp, document["path"])
        assert result.record is not None, document["path"]
        assert result.issues == [], (document["path"], result.issues)
        assert result.record.disposition is not None
        assert result.record.disposition.value is Disposition(facts["disposition"])
        assert result.record.applies_to_revision is not None
        assert result.record.applies_to_revision.value == facts["stamp_revision"]
        assert result.record.reviewer_name is not None
        assert result.record.reviewer_name.value == facts["reviewer"]
        assert result.record.stamp_date is not None
        assert result.record.stamp_date.value == date.fromisoformat(facts["reviewed_on"])
        assert result.record.reviewer_role is not None
        assert result.record.reviewer_role.value.value == (
            result.record.reviewer_role.evidence.quote.lower().replace(" ", "_")
        )


@pytest.mark.parametrize("project", DEV_AND_CALIBRATION)
def test_native_transmittals_match_printed_facts(project: str) -> None:
    for document in _documents(project, "transmittal"):
        result = _read(read_transmittal, document["path"])
        record = result.record
        assert record is not None, document["path"]
        facts = document["facts"]
        assert result.issues == [], (document["path"], result.issues)
        assert record.transmittal_number is not None
        assert record.transmittal_number.value == facts["number"]
        assert record.transmittal_date is not None
        assert record.transmittal_date.value == date.fromisoformat(facts["sent"])
        assert record.submittal_number is not None
        assert record.submittal_number.value == facts["submittal_number"]
        assert record.revision is not None
        assert record.revision.value == facts["revision"]
        pages = read_pdf((DATA / document["path"]).read_bytes())
        for value in _grounded_transmittal(result.record):
            assert is_grounded_in(value.evidence, pages), value.evidence.quote
        if "action" in facts:
            assert record.disposition is not None
            assert record.disposition.value is Disposition.parse(facts["action"])


def test_missing_stamp_is_not_guessed() -> None:
    path = "ALPHA/SWGR-B/262300-004_RevB.pdf"
    result = _read(read_stamp, path)
    assert result.record is not None
    assert result.record.disposition is None
    assert any(issue.field == "stamp.disposition" for issue in result.issues)


@pytest.mark.parametrize("selection", ["missing", "conflicting"])
def test_stamp_requires_exactly_one_checked_box(selection: str) -> None:
    path = DATA / "ALPHA/SWGR-A/262300-003_RevA_reviewed.pdf"
    data = path.read_bytes()
    pages = read_pdf(data)
    first = pages[0]
    if selection == "missing":
        words = [word for word in first.words if word.text != "[X]"]
    else:
        words = [
            word.model_copy(update={"text": "[X]"}) if word.text == "[" else word
            for word in first.words
        ]
        assert sum(word.text == "[X]" for word in words) > 1
    pages[0] = first.model_copy(update={"words": words})
    result = extract_stamp(pages, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())
    assert result.record.disposition is None
    assert any(
        issue.field == "stamp.disposition" and issue.reason == selection for issue in result.issues
    )


def test_native_stamp_can_read_checked_rejected() -> None:
    path = DATA / "ALPHA/SWGR-A/262300-003_RevA_reviewed.pdf"
    data = path.read_bytes()
    pages = read_pdf(data)
    first = pages[0]
    rejected = next(word for word in first.words if word.text == "REJECTED")
    pages[0] = first.model_copy(
        update={
            "words": [
                word.model_copy(update={"text": "[X]"})
                if word.text == "["
                and word.block == rejected.block
                and word.source_line == rejected.source_line
                else word
                for word in first.words
                if word.text != "[X]"
                and not (
                    word.text == "]"
                    and word.block == rejected.block
                    and word.source_line == rejected.source_line
                )
            ],
        }
    )
    result = extract_stamp(pages, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())
    assert result.issues == []
    assert result.record.disposition is not None
    assert result.record.disposition.value is Disposition.REJECTED
    assert is_grounded_in(result.record.disposition.evidence, pages)


def test_stamp_revision_printed_against_its_label_is_grounded() -> None:
    """A fax or scan often prints ``RevA`` with no space; the revision is still ``A``."""
    path = DATA / "ALPHA/SWGR-A/262300-003_RevA_reviewed.pdf"
    data = path.read_bytes()
    pages = read_pdf(data)
    first = pages[0]
    words = list(first.words)
    for index, word in enumerate(words[:-1]):
        after = words[index + 1]
        if (
            word.text == "Rev"
            and after.text == "A"
            and (word.block, word.source_line) == (after.block, after.source_line)
            and any(w.text == "Submittal" and w.source_line == word.source_line for w in words)
        ):
            box = (word.bbox[0], word.bbox[1], after.bbox[2], after.bbox[3])
            words[index] = word.model_copy(update={"text": "RevA", "bbox": box})
            del words[index + 1]
            break
    else:
        pytest.fail("no stamp reference line with 'Rev A'")
    pages[0] = first.model_copy(update={"words": words})
    result = extract_stamp(pages, doc_id="doc_x", sha256=hashlib.sha256(data).hexdigest())
    revision = result.record.applies_to_revision
    assert revision is not None
    assert revision.value == "A"
    assert revision.evidence.quote == "RevA"
    assert is_grounded_in(revision.evidence, pages)
    assert not [i for i in result.issues if i.field == "stamp.applies_to_revision"]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Corriebank Critical Power 26 32 13-106 / Revision A", None),
        ("Reference PO | EPO-2319", "EPO-2319"),
        ("Reference PO: EPO-2319", "EPO-2319"),
        ("Purchase order PO-ALPHA-1001", "PO-ALPHA-1001"),
    ],
)
def test_inline_po_reference_is_a_whole_word_with_a_digit(line: str, expected: str | None) -> None:
    assert inline_po(line) == expected
