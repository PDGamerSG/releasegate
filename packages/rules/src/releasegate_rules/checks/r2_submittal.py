"""R2: the controlling submittal revision is identified (SPEC §6).

The controlling submittal revision is the latest one on file, and it must be the one
that was reviewed. A stamp is valid only for the revision it names (SPEC §4.5).

**Fails** when a revision newer than the reviewed one exists without its own review:
the approval belongs to a superseded revision (adversarial case 4).

**Unresolved** when no submittal is on file, when no revision has a review stamp, when
the revision chain or a stamp's revision is unclear (tool 2's ambiguities), or when the
revision a stamp names was read below the policy's OCR threshold.

**Passes** when the latest revision is the reviewed one.
"""

from __future__ import annotations

import re

from releasegate_core.enums import Role, RuleId
from releasegate_rules.checks.inputs import controlling_records, low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ResolutionStatus, SubmittalResolution
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence
from releasegate_rules.rule import Rule

_CODE = re.compile(r"^[a-z][a-z0-9_]*$")
_ROLE_FOR = {
    "stamp_revision_unknown": Role.ENGINEER_OF_RECORD,
    "several_submittals": Role.DOCUMENT_CONTROLLER,
}


class ControllingSubmittalIdentified(Rule):
    id = RuleId.R2

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        sub = controlling_records(ctx).submittal
        if sub.status is ResolutionStatus.MISSING:
            return [
                self.unresolved(
                    code="R2.submittal_missing",
                    detail=f"No submittal for the package is on file as of {ctx.as_of_date}.",
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No submittal for the package is on file.",
                        evidence_needed="Every revision of the submittal, with its review "
                        "stamp and transmittal.",
                    ),
                )
            ]
        number = sub.submittal_number or "the submittal"
        inputs = {"submittal_number": number}
        if sub.latest is not None:
            inputs["latest_revision"] = sub.latest.revision.value
        inputs["reviewed_revision"] = sub.reviewed.revision.value if sub.reviewed else "none"
        results = self._shaky_stamps(sub, number, inputs, ctx)
        for ambiguity in sub.ambiguities:
            name = ambiguity.code if _CODE.match(ambiguity.code) else "submittal_ambiguous"
            results.append(
                self.unresolved(
                    code=f"R2.{name}",
                    detail=ambiguity.detail[0].upper() + ambiguity.detail[1:] + ".",
                    evidence=ambiguity.evidence,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=_ROLE_FOR.get(ambiguity.code, Role.DOCUMENT_CONTROLLER),
                        reason=ambiguity.detail,
                        evidence_needed=ambiguity.question,
                        question=ambiguity.question,
                    ),
                )
            )
        if sub.latest is not None and sub.reviewed is None and not sub.ambiguities:
            latest = sub.latest.revision.value
            results.append(
                self.unresolved(
                    code="R2.not_reviewed",
                    detail=f"No review stamp names any revision of {number}; the latest is "
                    f"revision {latest}.",
                    evidence=(sub.latest.revision.evidence,),
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"No review of {number} is on file.",
                        evidence_needed=f"The stamped review of revision {latest} of {number}.",
                        question=f"Has revision {latest} of {number} been reviewed?",
                    ),
                )
            )
        if results:
            return results
        if superseded := self._superseded(sub, number, inputs):
            return superseded
        latest, reviewed = sub.latest, sub.reviewed
        evidence = collect_evidence(
            [latest.revision.evidence] if latest else [],
            [s.applies_to_revision.evidence for s in sub.stamps if s.applies_to_revision],
        )
        if latest is None or reviewed is None or evidence is None:
            return [
                self.unresolved(
                    code="R2.submittal_ambiguous",
                    detail=f"The controlling revision of {number} could not be identified.",
                    inputs=inputs,
                )
            ]
        return [
            self.passed(
                code="R2.latest_reviewed",
                detail=f"Revision {latest.revision.value} of {number} is the latest on file, "
                "and the review stamp names it.",
                evidence=evidence,
                inputs=inputs,
            )
        ]

    def _superseded(
        self, sub: SubmittalResolution, number: str, inputs: dict[str, str]
    ) -> list[RuleResult]:
        if not sub.superseded_without_review or sub.latest is None or sub.reviewed is None:
            return []
        latest, reviewed = sub.latest.revision.value, sub.reviewed.revision.value
        evidence = (
            sub.latest.revision.evidence,
            *[s.applies_to_revision.evidence for s in sub.stamps if s.applies_to_revision],
        )
        return [
            self.failed(
                code="R2.superseded_without_review",
                detail=f"The review stamp names revision {reviewed} of {number}, but "
                f"revision {latest} supersedes it and has no review.",
                evidence=evidence,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.ENGINEER_OF_RECORD,
                    reason=f"Revision {latest} of {number} has not been reviewed.",
                    evidence_needed=f"A review stamp on revision {latest} of {number}.",
                ),
            )
        ]

    def _shaky_stamps(
        self, sub: SubmittalResolution, number: str, inputs: dict[str, str], ctx: RuleContext
    ) -> list[RuleResult]:
        results: list[RuleResult] = []
        for stamp in sub.stamps:
            named = stamp.applies_to_revision
            if named is None or not low_confidence(named.confidence, ctx):
                continue
            results.append(
                self.unresolved(
                    code="R2.stamp_revision_low_confidence",
                    detail=f"The revision on the stamp in {stamp.doc_id} was read as "
                    f"{named.value!r} with confidence {named.confidence:.2f}, below the policy "
                    f"threshold {ctx.policy.confidence.min_ocr_confidence:.2f}.",
                    evidence=(named.evidence,),
                    subject=stamp.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="The revision a stamp applies to could not be read reliably.",
                        evidence_needed=f"A clear scan or the native copy of the stamp in "
                        f"{stamp.doc_id}.",
                        question=f"Which revision of {number} does the stamp in "
                        f"{stamp.doc_id} apply to?",
                    ),
                )
            )
        return results
