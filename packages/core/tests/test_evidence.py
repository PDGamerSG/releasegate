import hashlib

import pytest
from pydantic import ValidationError

from releasegate_core.enums import EvidenceKind, Role, RuleStatus
from releasegate_core.evidence import Evidence, Finding, Handoff

SHA = hashlib.sha256(b"po rev 3").hexdigest()


def doc_evidence(**overrides: object) -> Evidence:
    fields: dict[str, object] = {
        "doc_id": "doc_po_alpha_r3",
        "sha256": SHA,
        "page": 2,
        "bbox": (72.0, 310.0, 540.0, 328.0),
        "quote": "Main breaker 4000AF/4000AT",
    }
    fields.update(overrides)
    return Evidence.model_validate(fields)


def test_document_evidence_with_page_and_bbox_is_valid() -> None:
    evidence = doc_evidence()
    assert evidence.kind is EvidenceKind.DOCUMENT
    assert evidence.bbox == (72.0, 310.0, 540.0, 328.0)


def test_spreadsheet_evidence_uses_sheet_and_row() -> None:
    evidence = doc_evidence(page=None, bbox=None, sheet="Authority", row=7, column="C")
    assert evidence.row == 7


def test_email_evidence_uses_locator() -> None:
    evidence = doc_evidence(page=None, bbox=None, locator="body")
    assert evidence.locator == "body"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"doc_id": None}, "doc_id"),
        ({"sha256": "…"}, "sha256"),
        ({"sha256": SHA.upper()}, "sha256"),
        ({"page": None, "bbox": None}, "page, a row or a locator"),
        ({"page": None, "locator": "body"}, "bbox needs the page"),
        ({"bbox": (10.0, 10.0, 5.0, 20.0)}, "x1 >= x0"),
        ({"quote": ""}, "quote"),
        ({"page": 0}, "page"),
    ],
)
def test_document_evidence_rejects_incomplete_citations(
    overrides: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        doc_evidence(**overrides)


def test_assumption_must_name_its_policy_source() -> None:
    with pytest.raises(ValidationError, match="source"):
        Evidence(kind=EvidenceKind.ASSUMPTION, quote="site buffer 14 days")
    evidence = Evidence(
        kind=EvidenceKind.ASSUMPTION,
        quote="site buffer 14 days",
        source="policies/alpha.yaml#window.site_buffer_days",
    )
    assert evidence.doc_id is None


def test_evidence_is_immutable() -> None:
    evidence = doc_evidence()
    with pytest.raises(ValidationError):
        evidence.page = 3  # type: ignore[misc]


@pytest.mark.parametrize("status", [RuleStatus.PASS, RuleStatus.FAIL])
def test_decisive_finding_without_evidence_is_rejected(status: RuleStatus) -> None:
    with pytest.raises(ValidationError, match="needs evidence"):
        Finding(rule="R5", status=status, detail="Main breaker frame differs")


def test_unresolved_finding_may_stand_without_evidence() -> None:
    finding = Finding(rule="R6", status=RuleStatus.UNRESOLVED, detail="No authority matrix")
    assert finding.evidence == []


def test_failing_finding_with_evidence_is_valid() -> None:
    finding = Finding(
        rule="R5",
        status=RuleStatus.FAIL,
        detail="Main breaker frame: PO Rev 3 = 4000 A; approved submittal Rev 2 = 3200 A",
        evidence=[doc_evidence()],
    )
    assert finding.evidence[0].quote.startswith("Main breaker")


def test_handoff_requires_role_reason_and_evidence_needed() -> None:
    with pytest.raises(ValidationError):
        Handoff(role=Role.ENGINEER_OF_RECORD, reason="", evidence_needed="x")
    handoff = Handoff(
        role=Role.ENGINEER_OF_RECORD,
        reason="Configuration changed after approval",
        evidence_needed="Approved resubmittal covering PO Rev 3 configuration",
    )
    assert handoff.question is None
