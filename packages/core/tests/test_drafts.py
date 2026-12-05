"""Draft models: always a draft, every point traced, every citation numbered and used."""

import hashlib
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from releasegate_core.drafts import MAX_DRAFT_ENVELOPES, Draft, DraftRequest
from releasegate_core.enums import DraftKind, EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.ids import IdPrefix, new_id

SHA = hashlib.sha256(b"po rev 3").hexdigest()
RUN = new_id(IdPrefix.RUN)


def evidence(quote: str) -> Evidence:
    return Evidence(doc_id="po-alpha-1001-r3", sha256=SHA, page=2, quote=quote)


def draft(**overrides: Any) -> Draft:
    fields: dict[str, Any] = {
        "draft_id": new_id(IdPrefix.DRAFT),
        "kind": DraftKind.RESUBMITTAL_REQUEST,
        "project_id": "ALPHA",
        "package_id": "SWGR-A",
        "to_role": Role.SUPPLIER,
        "from_role": Role.BUYER,
        "subject": "Request for resubmittal: ALPHA SWGR-A",
        "points": [
            {
                "text": "Main bus ampacity differs.",
                "sources": [
                    {
                        "run_id": RUN,
                        "tool": ToolName.MATCH_CONFIGURATION,
                        "rule": "configuration.main_bus_ampacity",
                        "status": RuleStatus.FAIL,
                    }
                ],
                "cites": [1],
            }
        ],
        "citations": [evidence("4000 A")],
        "body": "DRAFT. Not sent.",
        "synthetic_data": True,
    }
    fields.update(overrides)
    return Draft.model_validate(fields)


def envelope() -> Envelope:
    return Envelope(
        tool=ToolName.MATCH_CONFIGURATION,
        run_id=RUN,
        as_of=datetime(2026, 12, 4, tzinfo=UTC),
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=1.0,
        summary="matched",
    )


def test_a_valid_draft_is_always_a_draft() -> None:
    made = draft()
    assert made.status == "draft"
    assert made.kind is DraftKind.RESUBMITTAL_REQUEST


def test_no_draft_can_claim_to_be_sent() -> None:
    with pytest.raises(ValidationError):
        draft(status="sent")


def test_a_point_without_a_source_is_refused() -> None:
    with pytest.raises(ValidationError):
        draft(points=[{"text": "Unsupported claim.", "sources": [], "cites": []}])


def test_a_citation_number_outside_the_list_is_refused() -> None:
    points = [dict(draft().points[0].model_dump(), cites=[2])]
    with pytest.raises(ValidationError, match="cites \\[2\\]"):
        draft(points=points)


def test_an_unused_citation_is_refused() -> None:
    with pytest.raises(ValidationError, match="not cited"):
        draft(citations=[evidence("4000 A"), evidence("3200 A")])


def test_draft_ids_carry_the_draft_prefix() -> None:
    with pytest.raises(ValidationError):
        draft(draft_id=new_id(IdPrefix.RUN))


def test_a_request_needs_between_one_and_the_maximum_envelopes() -> None:
    assert len(DraftRequest(envelopes=[envelope()]).envelopes) == 1
    with pytest.raises(ValidationError):
        DraftRequest(envelopes=[])
    with pytest.raises(ValidationError):
        DraftRequest(envelopes=[envelope()] * (MAX_DRAFT_ENVELOPES + 1))


def test_a_request_reads_envelopes_by_their_schema_alias() -> None:
    raw = envelope().model_dump(mode="json")
    assert raw["schema"] == "releasegate/1.0"
    assert DraftRequest.model_validate({"envelopes": [raw]}).envelopes[0] == envelope()
