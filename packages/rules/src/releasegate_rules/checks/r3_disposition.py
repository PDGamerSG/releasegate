"""R3: the disposition on the reviewed revision permits fabrication (SPEC §6).

Every stamp naming the reviewed revision is checked, so a second reviewer's
"Revise and Resubmit" is never hidden by a first reviewer's approval.

**Fails** on Revise and Resubmit or Rejected, and on For Record Only unless the policy
(``approvals.for_record_only_permits_release``) lets it release. The finding cites the
policy line either way.

**Unresolved** when no revision has a review stamp, when a stamp is unreadable
(adversarial case 10: a rescan is requested), when no disposition is ticked or it was
read below the policy's OCR threshold, or when a transmittal for the same revision
states a different disposition. A written approval (an email read as a stamp) is a
second approval, not the returned stamp, so the transmittal is compared with the
returned stamps when there are any.

**Passes** on Approved or Approved as Noted. Approved as Noted notes are R4's concern.
"""

from __future__ import annotations

from releasegate_core.enums import Disposition, ExtractionMethod, Role, RuleId
from releasegate_core.records import Readability, Stamp
from releasegate_rules.checks.inputs import controlling_records, low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import SubmittalResolution
from releasegate_rules.result import HandoffHint, RuleResult
from releasegate_rules.revisions import same_revision
from releasegate_rules.rule import Rule

_PERMITS = frozenset({Disposition.APPROVED, Disposition.APPROVED_AS_NOTED})
_REFUSES = frozenset({Disposition.REVISE_AND_RESUBMIT, Disposition.REJECTED})
_WORDS = {
    Disposition.APPROVED: "Approved",
    Disposition.APPROVED_AS_NOTED: "Approved as Noted",
    Disposition.REVISE_AND_RESUBMIT: "Revise and Resubmit",
    Disposition.REJECTED: "Rejected",
    Disposition.FOR_RECORD_ONLY: "For Record Only",
}
_RECORD_ONLY = "approvals.for_record_only_permits_release"


def _rescan(stamp: Stamp, why: str) -> HandoffHint:
    return HandoffHint(
        role=Role.DOCUMENT_CONTROLLER,
        reason=why,
        evidence_needed=f"A rescan or retake of the stamp in {stamp.doc_id}, or its native copy.",
        question=f"Which disposition is ticked on the stamp in {stamp.doc_id}?",
    )


class DispositionPermitsFabrication(Rule):
    id = RuleId.R3

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        sub = controlling_records(ctx).submittal
        number = sub.submittal_number or "the submittal"
        if sub.reviewed is None or not sub.stamps:
            unreadable = [
                self.unresolved(
                    code="R3.stamp_unreadable",
                    detail=f"The stamp in {stamp.doc_id} could not be read.",
                    subject=stamp.doc_id,
                    handoff=_rescan(stamp, "The review stamp is unreadable."),
                )
                for stamp in ctx.records.stamps
                if stamp.readability is Readability.UNREADABLE
                and (stamp.stamp_date is None or stamp.stamp_date.value <= ctx.as_of_date)
            ]
            if unreadable:
                return unreadable
            return [
                self.unresolved(
                    code="R3.no_review",
                    detail=f"No review stamp names a revision of {number} on file, so no "
                    "disposition can be read.",
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"No review of {number} is on file.",
                        evidence_needed=f"The stamped review of the latest revision of {number}.",
                    ),
                )
            ]
        revision = sub.reviewed.revision.value
        inputs = {"submittal_number": number, "reviewed_revision": revision}
        results = [self._stamp(stamp, revision, number, inputs, ctx) for stamp in sub.stamps]
        results += self._transmittals(sub, revision, number, inputs, ctx)
        return results

    def _stamp(
        self,
        stamp: Stamp,
        revision: str,
        number: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult:
        where = f"the stamp in {stamp.doc_id}"
        located = [stamp.applies_to_revision.evidence] if stamp.applies_to_revision else []
        if stamp.readability is Readability.UNREADABLE:
            return self.unresolved(
                code="R3.stamp_unreadable",
                detail=f"{where[0].upper()}{where[1:]} on revision {revision} of {number} "
                "could not be read.",
                evidence=located,
                subject=stamp.doc_id,
                inputs=inputs,
                handoff=_rescan(stamp, "The review stamp is unreadable."),
            )
        named = stamp.applies_to_revision
        if named is None or low_confidence(named.confidence, ctx):
            return self.unresolved(
                code="R3.stamp_revision_uncertain",
                detail=f"The revision named by {where} could not be read reliably.",
                evidence=located,
                subject=stamp.doc_id,
                inputs=inputs,
                handoff=_rescan(stamp, "The revision on the stamp is uncertain."),
            )
        read = stamp.disposition
        if read is None:
            return self.unresolved(
                code="R3.no_disposition",
                detail=f"No disposition is ticked or legible on {where} on revision "
                f"{revision} of {number}.",
                evidence=located,
                subject=stamp.doc_id,
                inputs=inputs,
                handoff=_rescan(stamp, "No disposition could be read on the review stamp."),
            )
        if low_confidence(read.confidence, ctx):
            return self.unresolved(
                code="R3.disposition_low_confidence",
                detail=f"The disposition on {where} was read as {_WORDS[read.value]} with "
                f"confidence {read.confidence:.2f}, below the policy threshold "
                f"{ctx.policy.confidence.min_ocr_confidence:.2f}.",
                evidence=(read.evidence,),
                subject=stamp.doc_id,
                inputs=inputs,
                handoff=_rescan(stamp, "The disposition could not be read reliably."),
            )
        words = _WORDS[read.value]
        stamped = f"{where[0].upper()}{where[1:]} marks revision {revision} of {number} {words}"
        stamp_inputs = {**inputs, "disposition": read.value.value}
        if read.value in _PERMITS:
            return self.passed(
                code="R3.permits",
                detail=f"{stamped}, which permits fabrication.",
                evidence=(read.evidence, *located),
                subject=stamp.doc_id,
                inputs=stamp_inputs,
            )
        if read.value in _REFUSES:
            return self.failed(
                code=f"R3.{read.value.value}",
                detail=f"{stamped}, which does not permit fabrication.",
                evidence=(read.evidence, *located),
                subject=stamp.doc_id,
                inputs=stamp_inputs,
                handoff=HandoffHint(
                    role=Role.SUPPLIER,
                    reason=f"The submittal was returned {words}.",
                    evidence_needed=f"A revised submittal for {number} and its review.",
                ),
            )
        allowed, policy_line = ctx.setting(_RECORD_ONLY)
        if allowed is True:
            return self.passed(
                code="R3.for_record_only_permitted",
                detail=f"{stamped}, and the project policy lets For Record Only release.",
                evidence=(read.evidence, *located, policy_line),
                subject=stamp.doc_id,
                inputs=stamp_inputs,
            )
        return self.failed(
            code="R3.for_record_only",
            detail=f"{stamped}, and the project policy requires an approval to release.",
            evidence=(read.evidence, *located, policy_line),
            subject=stamp.doc_id,
            inputs=stamp_inputs,
            handoff=HandoffHint(
                role=Role.ENGINEER_OF_RECORD,
                reason="A For Record Only review does not permit release under this policy.",
                evidence_needed=f"An approval of revision {revision} of {number}.",
            ),
        )

    def _transmittals(
        self,
        sub: SubmittalResolution,
        revision: str,
        number: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> list[RuleResult]:
        physical = [s for s in sub.stamps if s.method is not ExtractionMethod.EMAIL]
        stamped = {s.disposition.value for s in physical or sub.stamps if s.disposition is not None}
        results: list[RuleResult] = []
        for transmittal in ctx.records.transmittals:
            sent = transmittal.transmittal_date
            if sent is not None and sent.value > ctx.as_of_date:
                continue
            stated = transmittal.disposition
            if stated is None or transmittal.revision is None:
                continue
            if not same_revision(transmittal.revision.value, revision):
                continue
            if transmittal.submittal_number is not None and " ".join(
                transmittal.submittal_number.value.split()
            ) != " ".join(number.split()):
                continue
            if stamped == {stated.value}:
                continue
            shown = ", ".join(sorted(_WORDS[d] for d in stamped)) or "no legible disposition"
            results.append(
                self.unresolved(
                    code="R3.transmittal_disagrees",
                    detail=f"Transmittal {transmittal.doc_id} states {_WORDS[stated.value]} "
                    f"for revision {revision} of {number}, but the stamp shows {shown}.",
                    evidence=(
                        stated.evidence,
                        *[s.disposition.evidence for s in sub.stamps if s.disposition],
                    ),
                    subject=transmittal.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.ENGINEER_OF_RECORD,
                        reason="The transmittal and the review stamp disagree on the disposition.",
                        evidence_needed=f"The disposition that applies to revision {revision} "
                        f"of {number}.",
                        question=f"Is revision {revision} of {number} "
                        f"{_WORDS[stated.value]} or {shown}?",
                    ),
                )
            )
        return results
