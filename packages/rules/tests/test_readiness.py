"""check_release_readiness end to end: tools 2 to 5, the rules, the decision, the envelope."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from pydantic import BaseModel

from releasegate_core.enums import (
    DocType,
    EnvelopeStatus,
    ExtractionMethod,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords, SourceDocument
from releasegate_core.replay import replay
from releasegate_core.snapshot import snapshot_hash
from releasegate_rules import checks, readiness
from releasegate_rules.checks import (
    ControllingPoExecuted,
    ControllingSubmittalIdentified,
    DispositionPermitsFabrication,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.readiness import (
    HOLD_CODE,
    check_release_readiness,
    default_registry,
    rule_classes,
)
from releasegate_rules.registry import RuleRegistry
from releasegate_rules.result import RuleResult
from releasegate_rules.rule import Rule

from .conftest import make_policy, make_records
from .test_controlling import D1, D2, D3, po, stamp, sub

PO_DOC = "po-po-alpha-1001-r1"
LATER = [RuleId.R4, RuleId.R5, RuleId.R6, RuleId.R7, RuleId.R8, RuleId.R9, RuleId.R10]


def native(doc: str, method: ExtractionMethod = ExtractionMethod.NATIVE_TEXT) -> SourceDocument:
    sha = hashlib.sha256(doc.encode()).hexdigest()
    return SourceDocument(doc_id=doc, sha256=sha, doc_type=DocType.PURCHASE_ORDER, method=method)


def good_package(**overrides: Any) -> PackageRecords:
    """An executed PO and an approved latest submittal: R1 to R3 pass."""
    values: dict[str, Any] = {
        "documents": [native(PO_DOC), native("sub-b"), native(f"stamp-b-{D2.isoformat()}")],
        "po_revisions": [po("1", D1)],
        "submittal_revisions": [sub("B", D1)],
        "stamps": [stamp("B", D2)],
    }
    values.update(overrides)
    return make_records(**values)


def r1_to_r3() -> RuleRegistry:
    return RuleRegistry(
        [ControllingPoExecuted(), ControllingSubmittalIdentified(), DispositionPermitsFabrication()]
    )


class CitesThePo(Rule):
    """Passes, citing the PO revision label on file. Stands in for rules not built yet."""

    def __init__(self, rule_id: RuleId, inputs: dict[str, str] | None = None) -> None:
        self.id = rule_id
        self.inputs = inputs

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        code = "partial_release" if self.inputs else "cited"
        evidence = ctx.records.po_revisions[0].revision.evidence
        return [
            self.passed(
                code=f"{self.id.value}.{code}",
                detail=f"{self.id.value} passes on the PO.",
                evidence=(evidence,),
                inputs=self.inputs,
            )
        ]


def all_cited(partial: dict[str, str] | None = None) -> RuleRegistry:
    return RuleRegistry(CitesThePo(rule, partial if rule is RuleId.R9 else None) for rule in RuleId)


def valid(envelope: Envelope) -> Envelope:
    """The envelope survives a JSON round trip through its own validators."""
    return Envelope.model_validate(envelope.model_dump(mode="json", by_alias=True))


# --- Registration --------------------------------------------------------------------


def test_the_default_registry_holds_every_exported_rule() -> None:
    classes = rule_classes()
    assert {
        ControllingPoExecuted,
        ControllingSubmittalIdentified,
        DispositionPermitsFabrication,
    } <= set(classes)
    registry = default_registry()
    assert registry.ids == sorted((cls.id for cls in classes), key=list(RuleId).index)


def test_exports_that_are_not_rules_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "NOT_A_RULE", object(), raising=False)
    monkeypatch.setattr(checks, "__all__", [*checks.__all__, "NOT_A_RULE", "Rule"])
    monkeypatch.setattr(checks, "Rule", Rule, raising=False)
    assert Rule not in rule_classes()
    assert len(rule_classes()) == len(default_registry())


# --- Decisions -----------------------------------------------------------------------


def test_with_only_r1_to_r3_registered_a_package_is_never_ready() -> None:
    envelope = valid(check_release_readiness(good_package(), make_policy(), registry=r1_to_r3()))
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    by_rule = {f.rule: f for f in envelope.findings}
    assert [by_rule[r.value].status for r in (RuleId.R1, RuleId.R2, RuleId.R3)] == [
        RuleStatus.PASS
    ] * 3
    assert all(by_rule[r.value].code == f"{r.value}.not_registered" for r in LATER)
    assert [h.rule for h in envelope.handoffs] == [r.value for r in LATER]
    assert envelope.handoff == envelope.handoffs[0]
    assert "R4, R5, R6, R7, R8, R9, R10" in envelope.warnings[0]
    assert envelope.summary.startswith("SWGR-A needs a person: 7 rules unresolved (R4,")
    assert envelope.result["rules_registered"] == ["R1", "R2", "R3"]
    assert "rules_not_registered" in envelope.confidence_basis
    assert envelope.confidence == 0.3


def test_the_default_registry_never_calls_a_sparse_package_ready() -> None:
    envelope = valid(check_release_readiness(good_package(), make_policy()))
    assert envelope.status in {EnvelopeStatus.NEEDS_HUMAN, EnvelopeStatus.BLOCKED}
    assert envelope.handoff is not None
    assert envelope.tool is ToolName.CHECK_RELEASE_READINESS


def test_an_unsigned_latest_po_blocks_and_goes_to_the_buyer() -> None:
    records = good_package(po_revisions=[po("1", D1), po("2", D3, executed=False)])
    envelope = valid(check_release_readiness(records, make_policy(), registry=r1_to_r3()))
    assert envelope.status is EnvelopeStatus.BLOCKED
    assert envelope.summary.startswith(
        "SWGR-A is blocked by 1 failing rule: R1 (Controlling PO revision identified and "
        "executed): "
    )
    assert envelope.handoff is not None
    assert (envelope.handoff.role, envelope.handoff.rule) == (Role.BUYER, "R1")
    assert envelope.result["decision"]["failing"] == ["R1"]
    assert "decisive_failures" in envelope.confidence_basis


def test_every_rule_passing_on_cited_records_is_ready() -> None:
    envelope = valid(check_release_readiness(good_package(), make_policy(), registry=all_cited()))
    assert envelope.status is EnvelopeStatus.READY
    assert [f.rule for f in envelope.findings] == [r.value for r in RuleId]
    assert all(f.status is RuleStatus.PASS and f.evidence for f in envelope.findings)
    assert (envelope.handoff, envelope.handoffs, envelope.warnings) == (None, [], [])
    assert envelope.confidence == 1.0
    assert envelope.confidence_basis == [
        "grounded_all_fields",
        "native_text_layer",
        "deterministic_rules",
        "all_rules_decided",
    ]
    assert envelope.summary == (
        "SWGR-A is ready for release: every rule R1 to R10 passes with cited evidence."
    )


def test_a_partial_release_states_the_released_scope() -> None:
    partial = {"scope": "Sections 1 and 2 only", "sections": "1,2"}
    envelope = valid(
        check_release_readiness(good_package(), make_policy(), registry=all_cited(partial))
    )
    assert envelope.status is EnvelopeStatus.READY_PARTIAL
    assert "only Sections 1 and 2 only (sections 1,2)" in envelope.summary
    scope = envelope.result["decision"]["released_scope"]
    assert (scope["scope"], scope["sections"]) == ("Sections 1 and 2 only", "1,2")


def test_a_ready_decision_below_the_confidence_floor_is_held() -> None:
    records = good_package(documents=[native(PO_DOC, ExtractionMethod.OCR)])
    policy = make_policy(confidence={"min_decision_confidence": 0.99})
    envelope = valid(check_release_readiness(records, policy, registry=all_cited()))
    assert envelope.status is EnvelopeStatus.NEEDS_HUMAN
    assert envelope.confidence == 0.95
    assert envelope.confidence_basis[-1] == "below_decision_floor"
    held = envelope.findings[-1]
    assert (held.rule, held.status, held.code) == ("confidence", RuleStatus.UNRESOLVED, HOLD_CODE)
    assert envelope.handoff is not None
    assert (envelope.handoff.role, envelope.handoff.rule) == (
        Role.DOCUMENT_CONTROLLER,
        "confidence",
    )
    assert PO_DOC in envelope.handoff.evidence_needed
    assert envelope.result["decision"]["hold"]["would_be"] == "ready"
    assert "below the policy floor 0.99" in envelope.summary


# --- The envelope --------------------------------------------------------------------


def test_the_result_carries_the_proof_trace_and_specialist_summaries() -> None:
    envelope = check_release_readiness(good_package(), make_policy(), registry=r1_to_r3())
    trace = envelope.result["proof_trace"]
    assert [entry["rule"] for entry in trace] == [r.value for r in RuleId]
    assert trace[0]["title"] == "Controlling PO revision identified and executed"
    assert trace[0]["status"] == "pass"
    specialists = envelope.result["specialists"]
    assert list(specialists) == [
        "resolve_controlling_records",
        "match_configuration",
        "check_authority",
        "track_review_notes",
    ]
    assert specialists["resolve_controlling_records"]["status"] == "ok"
    assert all("run_id" not in summary for summary in specialists.values())
    assert envelope.model_usage == []
    assert envelope.run_id.startswith("run_")


def test_a_replay_of_the_same_inputs_is_identical() -> None:
    records = good_package()
    policy = make_policy()
    snapshot = records.model_dump(mode="json")
    stored = check_release_readiness(records, policy).model_dump(mode="json", by_alias=True)

    def decide_again(snap: dict[str, Any]) -> Envelope:
        return check_release_readiness(PackageRecords.model_validate(snap), policy)

    outcome = replay(snapshot, snapshot_hash(snapshot), stored, decide_again)
    assert outcome.identical, outcome.differences


@pytest.mark.parametrize(
    ("records_synthetic", "policy_synthetic", "expected"),
    [(True, True, True), (False, True, True), (True, False, True), (False, False, False)],
)
def test_synthetic_data_is_propagated(
    records_synthetic: bool, policy_synthetic: bool, expected: bool
) -> None:
    records = good_package(synthetic_data=records_synthetic)
    policy = make_policy(synthetic=policy_synthetic)
    envelope = check_release_readiness(records, policy, registry=r1_to_r3())
    assert envelope.synthetic_data is expected


def test_supplied_specialist_outputs_are_used_and_hashed() -> None:
    records = good_package()
    policy = make_policy()
    controlling = resolve_controlling_records(records, policy)
    supplied = check_release_readiness(
        records,
        policy,
        outputs={ToolName.RESOLVE_CONTROLLING_RECORDS: controlling},
        registry=r1_to_r3(),
    )
    computed = check_release_readiness(records, policy, registry=r1_to_r3())
    assert list(supplied.result["specialists"]) == ["resolve_controlling_records"]
    assert supplied.result["input_hash"] != computed.result["input_hash"]
    assert supplied.status is computed.status


def test_outputs_of_other_tools_are_refused() -> None:
    class Window(BaseModel):
        days: int = 3

    with pytest.raises(ValueError, match="tools 2 to 5"):
        check_release_readiness(
            good_package(),
            make_policy(),
            outputs={ToolName.COMPUTE_RELEASE_WINDOW: Window()},
        )


def test_a_crashing_specialist_is_reported_and_never_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("Main breaker 4000AF")

    monkeypatch.setattr(readiness, "match_configuration", broken)
    envelope = valid(check_release_readiness(good_package(), make_policy(), registry=all_cited()))
    assert any("match_configuration could not run (RuntimeError)" in w for w in envelope.warnings)
    assert "4000AF" not in " ".join(envelope.warnings)
    assert "match_configuration" not in envelope.result["specialists"]


def test_records_of_another_project_are_refused() -> None:
    policy = Policy.model_validate(
        {**make_policy().model_dump(by_alias=True), "project_id": "BETA"}
    )
    with pytest.raises(ValueError, match="cannot be decided under"):
        check_release_readiness(good_package(), policy)


def test_a_run_id_can_be_given() -> None:
    run_id = new_id(IdPrefix.RUN)
    envelope = check_release_readiness(
        good_package(), make_policy(), registry=r1_to_r3(), run_id=run_id
    )
    assert envelope.run_id == run_id
