"""Readiness response for records submitted without their source documents."""

from releasegate_core.enums import DecisionStatus, Role, RuleId, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_core.records import PackageRecords
from releasegate_rules.decision import Decision


def unverified_readiness(records: PackageRecords, policy: Policy) -> Envelope:
    """Hold caller-supplied records until assess_package can ground them in the files."""
    if records.project_id != policy.project_id:
        raise ValueError(
            f"The policy is for {policy.project_id}, but the records name {records.project_id}."
        )
    scope = f"{records.project_id}/{records.package_id}"
    reason = f"This server has no verified source files for the submitted snapshot of {scope}."
    rule = RuleId.R10
    decision = Decision(status=DecisionStatus.NEEDS_HUMAN, unresolved=(rule,))
    handoff = Handoff(
        role=Role.DOCUMENT_CONTROLLER,
        reason=reason,
        evidence_needed=f"The original package and project source files for {scope} via "
        "assess_package (MCP) or POST /v1/assess (REST).",
        question=f"Can you submit the original source files for {scope} through assess_package?",
        rule=rule.value,
    )
    return Envelope(
        tool=ToolName.CHECK_RELEASE_READINESS,
        run_id=new_id(IdPrefix.RUN),
        as_of=records.as_of,
        project_id=records.project_id,
        package_id=records.package_id,
        synthetic_data=records.synthetic_data or policy.synthetic,
        status=decision.envelope_status,
        confidence=0.0,
        confidence_basis=["unverified_snapshot"],
        summary=reason,
        findings=[
            Finding(
                rule=rule.value,
                status=RuleStatus.UNRESOLVED,
                detail=reason,
                code="R10.unverified_snapshot",
            )
        ],
        handoff=handoff,
        handoffs=[handoff],
        result={
            "decision": decision.model_dump(mode="json"),
            "proof_trace": [],
            "policy_source": policy.source,
        },
    )
