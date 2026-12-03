import hashlib
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from releasegate_core.enums import EnvelopeStatus, Role, RuleId, RuleStatus, ToolName
from releasegate_core.envelope import SCHEMA_VERSION, Envelope, ModelUsage
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id

SHA = hashlib.sha256(b"doc").hexdigest()
EVIDENCE = Evidence(doc_id="doc_x", sha256=SHA, page=1, quote="NO EXCEPTIONS TAKEN")
HANDOFF = Handoff(
    role=Role.ENGINEER_OF_RECORD, reason="Needs review", evidence_needed="Approved resubmittal"
)


def make(**overrides: object) -> Envelope:
    fields: dict[str, object] = {
        "tool": ToolName.MATCH_CONFIGURATION,
        "run_id": new_id(IdPrefix.RUN),
        "as_of": datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
        "project_id": "ALPHA",
        "package_id": "SWGR-A",
        "synthetic_data": True,
        "status": EnvelopeStatus.OK,
        "confidence": 0.9,
        "summary": "All release-critical attributes match.",
    }
    fields.update(overrides)
    return Envelope.model_validate(fields)


def all_rules_pass() -> list[Finding]:
    return [
        Finding(rule=rule.value, status=RuleStatus.PASS, detail="ok", evidence=[EVIDENCE])
        for rule in RuleId
    ]


def test_minimal_envelope_serializes_schema_by_alias() -> None:
    envelope = make()
    payload = envelope.model_dump(mode="json")
    assert payload["schema"] == SCHEMA_VERSION
    assert "schema_version" not in payload
    assert Envelope.model_validate_json(envelope.to_json()) == envelope


def test_naive_as_of_is_rejected() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        make(as_of=datetime(2026, 12, 4, 10, 0))


@pytest.mark.parametrize("run_id", ["run_01J...", "doc_01JE5ZZZZZZZZZZZZZZZZZZZZZ", ""])
def test_run_id_must_be_prefixed_ulid(run_id: str) -> None:
    with pytest.raises(ValidationError):
        make(run_id=run_id)


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_confidence_is_bounded(confidence: float) -> None:
    with pytest.raises(ValidationError):
        make(confidence=confidence)


@pytest.mark.parametrize("status", [EnvelopeStatus.BLOCKED, EnvelopeStatus.NEEDS_HUMAN])
def test_blocked_and_needs_human_require_a_handoff(status: EnvelopeStatus) -> None:
    with pytest.raises(ValidationError, match="hand-off"):
        make(status=status)


def test_handoffs_list_starts_with_primary() -> None:
    other = Handoff(role=Role.SUPPLIER, reason="Basis", evidence_needed="Quote")
    with pytest.raises(ValidationError, match="primary"):
        make(status=EnvelopeStatus.NEEDS_HUMAN, handoff=HANDOFF, handoffs=[other, HANDOFF])
    envelope = make(status=EnvelopeStatus.NEEDS_HUMAN, handoff=HANDOFF, handoffs=[HANDOFF, other])
    assert len(envelope.handoffs) == 2


def test_readiness_ready_requires_every_rule_passing() -> None:
    envelope = make(
        tool=ToolName.CHECK_RELEASE_READINESS,
        status=EnvelopeStatus.READY,
        findings=all_rules_pass(),
    )
    assert envelope.status is EnvelopeStatus.READY


@pytest.mark.parametrize("missing", list(RuleId))
def test_readiness_ready_rejected_when_any_rule_is_missing(missing: RuleId) -> None:
    findings = [f for f in all_rules_pass() if f.rule != missing.value]
    with pytest.raises(ValidationError, match=f"finding for {missing.value}"):
        make(tool=ToolName.CHECK_RELEASE_READINESS, status=EnvelopeStatus.READY, findings=findings)


@pytest.mark.parametrize("status", [RuleStatus.FAIL, RuleStatus.UNRESOLVED])
def test_readiness_ready_rejected_when_any_rule_does_not_pass(status: RuleStatus) -> None:
    findings = [
        *all_rules_pass(),
        Finding(rule="R4", status=status, detail="x", evidence=[EVIDENCE]),
    ]
    with pytest.raises(ValidationError, match="R4 to pass"):
        make(
            tool=ToolName.CHECK_RELEASE_READINESS,
            status=EnvelopeStatus.READY_PARTIAL,
            findings=findings,
        )


def test_readiness_blocked_requires_a_failing_rule() -> None:
    unresolved = Finding(rule="R6", status=RuleStatus.UNRESOLVED, detail="No matrix")
    with pytest.raises(ValidationError, match="failing rule"):
        make(
            tool=ToolName.CHECK_RELEASE_READINESS,
            status=EnvelopeStatus.BLOCKED,
            handoff=HANDOFF,
            findings=[unresolved],
        )


def test_readiness_needs_human_requires_an_unresolved_rule() -> None:
    with pytest.raises(ValidationError, match="unresolved rule"):
        make(
            tool=ToolName.CHECK_RELEASE_READINESS,
            status=EnvelopeStatus.NEEDS_HUMAN,
            handoff=HANDOFF,
            findings=all_rules_pass(),
        )


def test_total_cost_sums_model_usage() -> None:
    envelope = make(
        model_usage=[
            ModelUsage(model="claude-haiku-5-5", cost_usd=0.001),
            ModelUsage(model="claude-sonnet-5-5", cost_usd=0.02),
        ]
    )
    assert envelope.total_cost_usd == pytest.approx(0.021)


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="extra"):
        make(verdict="ready")
