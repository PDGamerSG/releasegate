"""R6: each approval of the reviewed revision was made with authority (SPEC §6).

Tool 4 (``check_authority``) checks every stamp on the reviewed submittal revision
against the authority matrix and the delegations in force on the signing date: the
signer, the action (approve submittals), the package type and the order value. It also
checks that each role the policy requires (the engineer of record, plus the owner's
representative for owner-furnished packages) approved with authority held in that role.
R6 reports one result per approval and one per required role. Written early-release
authorizations are R9's concern.

**Fails** when a signer was not authorized for the role, scope or value on the signature
date, for example under a delegation that ended the day before (adversarial case 5), or
when a required role has no authorized approval. A role finding cites the policy line.

**Unresolved** when no approval is on file; when no authority matrix is supplied; when
the signer, the signing date, the order value or a matrix or delegation term cannot be
read, or the signer matches a listed name only loosely; or when the signer, date or
value was read below the policy's OCR threshold.

**Passes** for each approval made with authority, citing the stamp and the matrix row or
delegation, and for each required role that such an approval covers.
"""

from __future__ import annotations

from releasegate_core.enums import Role, RuleId, RuleStatus
from releasegate_rules.authority import AuthorityCheck, RoleRequirement, Verdict
from releasegate_rules.checks.inputs import (
    authority_result,
    first_unknown,
    low_confidence,
    unconfirmed_authority,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence
from releasegate_rules.rule import Rule


def _sentence(text: str) -> str:
    return f"{text[0].upper()}{text[1:]}."


def _words(role: Role) -> str:
    return role.value.replace("_", " ")


class ApproverAuthorized(Rule):
    id = RuleId.R6

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        found = authority_result(ctx)
        inputs = {
            "package_type": found.package_type.value,
            "owner_furnished": "yes" if found.owner_furnished else "no",
            "required_roles": ", ".join(r.value for r in found.required_roles),
            "authority_matrix": "on file" if found.matrix_present else "missing",
        }
        results: list[RuleResult] = []
        if not found.approvals:
            results.append(
                self.unresolved(
                    code="R6.no_approval",
                    detail=_sentence(
                        "; ".join(found.problems) or "no approval of the submittal is on file"
                    ),
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No approval of the submittal is on file.",
                        evidence_needed="The stamped review of the submittal, showing the "
                        "reviewer's name and the date.",
                    ),
                )
            )
            if not found.matrix_present:
                results.append(
                    self.unresolved(
                        code="R6.no_matrix",
                        detail="No authority matrix is on file, so no approver's authority "
                        "can be checked.",
                        inputs=inputs,
                        handoff=HandoffHint(
                            role=Role.PROJECT_MANAGER,
                            reason="No authority matrix is on file.",
                            evidence_needed="The project's approval authority matrix and any "
                            "delegations.",
                        ),
                    )
                )
        results += [self._approval(check, inputs, ctx) for check in found.approvals]
        results += [self._role(role, inputs) for role in found.roles]
        return results

    def _approval(
        self, check: AuthorityCheck, inputs: dict[str, str], ctx: RuleContext
    ) -> RuleResult:
        act = check.act
        own = {
            **inputs,
            "signer": act.signer or "unreadable",
            "signed_on": act.day.isoformat() if act.day else "unknown",
            "order_value": f"{act.value:,.0f}" if act.value is not None else "unknown",
            "verdict": check.verdict.value,
        }
        if check.role is not None:
            own["authority_role"] = check.role.value
        if check.basis is not None:
            own["authority_basis"] = check.basis.value
        if check.verdict is Verdict.UNKNOWN:
            return self.unresolved(
                code=f"R6.{first_unknown(check).value}",
                detail=_sentence(check.detail),
                evidence=check.evidence,
                subject=act.doc_id,
                inputs=own,
                handoff=unconfirmed_authority(check),
            )
        if low_confidence(act.confidence, ctx):
            return self.unresolved(
                code="R6.low_confidence",
                detail=f"The signer, date or order value behind {act.doc_id} was read with "
                f"confidence {act.confidence:.2f}, below the policy threshold "
                f"{ctx.policy.confidence.min_ocr_confidence:.2f}.",
                evidence=check.evidence,
                subject=act.doc_id,
                inputs=own,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"Who signed {act.doc_id}, or when, could not be read reliably.",
                    evidence_needed=f"A clear copy or the native file of {act.doc_id}.",
                    question=f"Who signed {act.doc_id}, and on what date?",
                ),
            )
        evidence = collect_evidence(check.evidence)
        if evidence is None:  # Unreachable: a decided check has a readable signer.
            return self.unresolved(
                code="R6.approval_uncited",
                detail=f"The approval in {act.doc_id} could not be cited.",
                subject=act.doc_id,
                inputs=own,
            )
        if check.verdict is Verdict.AUTHORIZED:
            return self.passed(
                code="R6.signer_authorized",
                detail=_sentence(check.detail),
                evidence=evidence,
                subject=act.doc_id,
                inputs=own,
            )
        when = f" on {act.day}" if act.day else ""
        return self.failed(
            code="R6.signer_not_authorized",
            detail=_sentence(check.detail),
            evidence=evidence,
            subject=act.doc_id,
            inputs=own,
            handoff=HandoffHint(
                role=Role.ENGINEER_OF_RECORD,
                reason=f"The approval in {act.doc_id} was signed without authority.",
                evidence_needed=f"A review stamp signed by a person the authority matrix allows "
                f"to approve {act.package_type.value} submittals, or a delegation in force"
                f"{when} that covers this package.",
            ),
        )

    def _role(self, requirement: RoleRequirement, inputs: dict[str, str]) -> RuleResult:
        words = _words(requirement.role)
        subject = f"role.{requirement.role.value}"
        own = {**inputs, "role": requirement.role.value}
        evidence = collect_evidence(requirement.evidence)
        needed = (
            f"An approval of the submittal by the {words}, made with authority from the matrix "
            "or a valid delegation."
        )
        if evidence is None:  # Unreachable: tool 4 always cites the policy line.
            return self.unresolved(
                code="R6.role_uncited",
                detail=f"Whether the {words} approved could not be cited.",
                subject=subject,
                inputs=own,
            )
        match requirement.status:
            case RuleStatus.PASS:
                return self.passed(
                    code="R6.role_approved",
                    detail=f"The policy requires an approval by the {words}, and "
                    f"{' and '.join(requirement.approved_by)} approved with that authority.",
                    evidence=evidence,
                    subject=subject,
                    inputs=own,
                )
            case RuleStatus.FAIL:
                return self.failed(
                    code="R6.role_missing",
                    detail=f"The policy requires an approval by the {words}, and none on file "
                    "was made with that authority.",
                    evidence=evidence,
                    subject=subject,
                    inputs=own,
                    handoff=HandoffHint(
                        role=requirement.role,
                        reason=f"The submittal has no authorized approval by the {words}.",
                        evidence_needed=needed,
                    ),
                )
            case RuleStatus.UNRESOLVED:
                return self.unresolved(
                    code="R6.role_unconfirmed",
                    detail=f"The policy requires an approval by the {words}, and an approval "
                    "on file could not be confirmed.",
                    evidence=evidence,
                    subject=subject,
                    inputs=own,
                    handoff=HandoffHint(
                        role=requirement.role,
                        reason=f"No approval by the {words} could be confirmed.",
                        evidence_needed=needed,
                    ),
                )
