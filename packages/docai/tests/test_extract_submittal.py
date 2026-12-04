"""Native submittal, transmittal and review-stamp extraction."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

import pytest

from releasegate_core.enums import Disposition
from releasegate_core.records import Grounded, SubmittalRevision, Transmittal
from releasegate_docai.extract.submittal import read_submittal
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


def test_every_submittal_value_is_grounded() -> None:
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
