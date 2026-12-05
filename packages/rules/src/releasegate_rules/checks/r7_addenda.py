"""R7: no later addendum or spec change affects the package (SPEC §4.9, §6).

An addendum issued after the approval that affects the package means the submittal must
be reviewed again against it. The approved values are not compared with the addendum:
a change after approval sends the package back to the reviewer.

**Relevance** comes from what the addendum states, never from a guess:
- When it names the package types it applies to, it is relevant to a package of a
  listed type, unless every change it makes is to an attribute that is not
  release-critical for that type (the catalog, with the policy's
  ``configuration.critical_overrides``). It is not relevant to other package types.
- When it names no package type, it is relevant when it changes an attribute that is
  release-critical for this package type. It is not relevant when every change is to an
  attribute this type does not have or that is not release-critical here.
- Relevance is unclear when it names neither types nor structured changes, when its
  stated applicability has no citation, or when no catalog applies to the package type.

**The approval date** is the earliest stamp date on the reviewed revision (tool 2), as
tool 3 uses for changes after approval. Addenda dated after ``as_of`` are not known yet.

**Fails** when a relevant addendum is dated after the approval.

**Unresolved** when relevance is unclear for an addendum not dated before the approval;
when a relevant addendum's date is unknown or was read below the OCR threshold; when it
is dated the same day as the approval; when the approval date cannot be read; or when no
revision has been reviewed yet, so no review can be shown to account for it.

**Passes** when every known addendum predates the approval or is not relevant, citing
each one and the approval. With no addenda on file it passes citing the approval, or
the latest submittal or PO revision, that later addenda would be checked against.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from releasegate_core.catalog import CatalogError, load_catalog
from releasegate_core.enums import Role, RuleId
from releasegate_core.evidence import Evidence
from releasegate_core.records import Addendum
from releasegate_rules.checks.inputs import controlling_records, low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ControllingRecords
from releasegate_rules.result import HandoffHint, NonEmptyEvidence, RuleResult, collect_evidence
from releasegate_rules.rule import Rule


class _Relevance(StrEnum):
    RELEVANT = "relevant"
    NOT_RELEVANT = "not_relevant"
    UNCLEAR = "unclear"


@dataclass(frozen=True, slots=True)
class _Weighed:
    relevance: _Relevance
    why: str
    """Completes "Addendum 3 ...", for example "applies to transformer packages"."""
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True, slots=True)
class _Approval:
    revision: str | None
    """The reviewed revision, or ``None`` when no revision has a review stamp."""
    day: date | None
    """The earliest stamp date read at or above the OCR threshold."""
    unsure: bool
    """A stamp on the reviewed revision has no date read at or above the threshold."""
    evidence: tuple[Evidence, ...]


def _cite(first: Evidence, *groups: Iterable[Evidence]) -> NonEmptyEvidence:
    """``first`` and then every other citation once, in order."""
    rest = [e for e in dict.fromkeys(e for group in groups for e in group) if e != first]
    return (first, *rest)


def _words(key: str) -> str:
    return key.replace("_", " ")


def _criticality(ctx: RuleContext) -> dict[str, bool] | None:
    """Release-critical flag of each catalog attribute, or ``None`` without a catalog."""
    package_type = ctx.records.package_type
    try:
        catalog = load_catalog(package_type)
    except CatalogError:
        return None
    settings = ctx.policy.configuration
    return {
        a.key: settings.is_critical(package_type, a.key, a.release_critical)
        for a in catalog.attributes
    }


def _weigh(addendum: Addendum, ctx: RuleContext, critical: dict[str, bool] | None) -> _Weighed:
    package_type = ctx.records.package_type.value
    changes = addendum.changes
    decisive = [k for k in changes if critical is not None and critical.get(k, False)]
    decisive_evidence = tuple(changes[k].evidence for k in decisive)
    all_changes = tuple(c.evidence for c in changes.values())
    minor = (
        bool(changes)
        and critical is not None
        and all(k in critical and not critical[k] for k in changes)
    )
    listed = ", ".join(sorted(_words(k) for k in changes))
    which = "which is" if len(changes) == 1 else "which are"
    stated = addendum.affected_evidence
    if addendum.affected_package_types:
        types = ", ".join(t.value for t in addendum.affected_package_types)
        if ctx.records.package_type not in addendum.affected_package_types:
            if stated is None:
                return _Weighed(
                    _Relevance.UNCLEAR,
                    f"is read as applying to {types} packages, but that statement has no citation",
                    (),
                )
            return _Weighed(
                _Relevance.NOT_RELEVANT,
                f"applies to {types} packages, not {package_type}",
                (stated,),
            )
        cited = (stated,) if stated is not None else ()
        if minor:
            return _Weighed(
                _Relevance.NOT_RELEVANT,
                f"changes only {listed}, {which} not release-critical for {package_type}",
                cited + all_changes,
            )
        changed = f" and changes {', '.join(_words(k) for k in decisive)}" if decisive else ""
        return _Weighed(
            _Relevance.RELEVANT,
            f"applies to {package_type} packages{changed}",
            cited + decisive_evidence,
        )
    if not changes:
        return _Weighed(
            _Relevance.UNCLEAR,
            "names neither the package types it applies to nor the attributes it changes",
            (),
        )
    if critical is None:
        return _Weighed(
            _Relevance.UNCLEAR,
            f"changes {listed}, and no attribute catalog applies to {package_type} "
            "packages to tell whether that matters",
            all_changes,
        )
    if decisive:
        return _Weighed(
            _Relevance.RELEVANT,
            f"changes {', '.join(_words(k) for k in decisive)}, release-critical for "
            f"{package_type}",
            decisive_evidence,
        )
    return _Weighed(
        _Relevance.NOT_RELEVANT,
        f"changes only {listed}, {which} not release-critical for {package_type} packages",
        all_changes,
    )


def _approval(controlling: ControllingRecords, ctx: RuleContext) -> _Approval:
    sub = controlling.submittal
    if sub.reviewed is None:
        return _Approval(revision=None, day=None, unsure=False, evidence=())
    dated = [
        s.stamp_date
        for s in sub.stamps
        if s.stamp_date is not None and not low_confidence(s.stamp_date.confidence, ctx)
    ]
    first = min(dated, key=lambda d: d.value) if dated else None
    return _Approval(
        revision=sub.reviewed.revision.value,
        day=first.value if first else None,
        unsure=len(dated) < len(sub.stamps),
        evidence=(first.evidence,) if first else (sub.reviewed.revision.evidence,),
    )


def _reference(controlling: ControllingRecords, approval: _Approval) -> tuple[Evidence, ...]:
    if approval.evidence:
        return approval.evidence
    if controlling.submittal.latest is not None:
        return (controlling.submittal.latest.revision.evidence,)
    if controlling.po.latest is not None:
        return (controlling.po.latest.revision.evidence,)
    return ()


class NoLaterAddenda(Rule):
    id = RuleId.R7

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        controlling = controlling_records(ctx)
        approval = _approval(controlling, ctx)
        number = controlling.submittal.submittal_number or "the submittal"
        known = [
            a
            for a in ctx.records.addenda
            if a.issue_date is None or a.issue_date.value <= ctx.as_of_date
        ]
        inputs = {
            "reviewed_revision": approval.revision or "none",
            "approval_date": approval.day.isoformat() if approval.day else "unknown",
            "addenda_checked": str(len(known)),
        }
        critical = _criticality(ctx)
        results: list[RuleResult] = []
        notes: list[str] = []
        checked: list[Evidence] = []
        for addendum in known:
            weighed = _weigh(addendum, ctx, critical)
            outcome = self._decide(addendum, weighed, approval, number, inputs, ctx)
            if isinstance(outcome, RuleResult):
                results.append(outcome)
            else:
                notes.append(outcome[0])
                checked += outcome[1]
        if results:
            return results
        reference = _reference(controlling, approval)
        evidence = collect_evidence(checked, reference)
        if evidence is None:
            return [
                self.unresolved(
                    code="R7.no_records",
                    detail="No addendum, submittal or purchase order is on file as of "
                    f"{ctx.as_of_date}, so there is nothing to check addenda against.",
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No submittal or purchase order for the package is on file.",
                        evidence_needed="The purchase order, the submittal with its review "
                        "stamp, and every addendum issued for the project.",
                    ),
                )
            ]
        against = (
            f"the approval of revision {approval.revision} of {number} on {approval.day}"
            if approval.revision and approval.day
            else f"the documents on file as of {ctx.as_of_date}"
        )
        if not known:
            return [
                self.passed(
                    code="R7.no_addenda",
                    detail=f"No addendum is on file as of {ctx.as_of_date}; checked against "
                    f"{against}.",
                    evidence=evidence,
                    inputs=inputs,
                )
            ]
        return [
            self.passed(
                code="R7.no_later_addenda",
                detail=f"No addendum on file affects the package after {against}: "
                + "; ".join(notes)
                + ".",
                evidence=evidence,
                inputs=inputs,
            )
        ]

    def _decide(
        self,
        addendum: Addendum,
        weighed: _Weighed,
        approval: _Approval,
        number: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult | tuple[str, list[Evidence]]:
        label = addendum.number.value
        name = f"Addendum {label}"
        cited = [addendum.number.evidence, *weighed.evidence]
        if weighed.relevance is _Relevance.NOT_RELEVANT:
            return f"{name} {weighed.why}", cited
        issued = addendum.issue_date
        subject = addendum.doc_id
        if issued is None or low_confidence(issued.confidence, ctx):
            read = (
                f" was read as {issued.value} with confidence {issued.confidence:.2f}, below "
                f"the policy threshold {ctx.policy.confidence.min_ocr_confidence:.2f}"
                if issued is not None
                else " has no readable issue date"
            )
            return self.unresolved(
                code="R7.addendum_date_unknown",
                detail=f"{name} {weighed.why}, and its issue date{read}, so whether it came "
                "after the approval is unknown.",
                evidence=cited + ([issued.evidence] if issued else []),
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"The issue date of addendum {label} could not be read.",
                    evidence_needed=f"A legible copy of addendum {label} showing its issue date.",
                ),
            )
        cited.append(issued.evidence)
        rev = approval.revision
        if rev is None:
            return self.unresolved(
                code="R7.not_reviewed",
                detail=f"{name} ({issued.value}) {weighed.why}, and no revision of {number} "
                "has a review yet, so no review can be shown to account for it.",
                evidence=cited,
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.ENGINEER_OF_RECORD,
                    reason=f"Addendum {label} affects the package and no review is on file.",
                    evidence_needed=f"A review of the latest revision of {number} made "
                    f"against addendum {label}.",
                    question=f"Does the latest revision of {number} meet addendum {label}?",
                ),
            )
        day = approval.day
        if day is not None and issued.value < day and not approval.unsure:
            return (
                f"{name} ({issued.value}) predates the approval on {day}",
                [*cited, *approval.evidence],
            )
        if day is None or (issued.value < day and approval.unsure):
            return self.unresolved(
                code="R7.approval_date_unknown",
                detail=f"{name} ({issued.value}) {weighed.why}, but the date of a review "
                f"stamp on revision {rev} of {number} could not be read, so whether the "
                "addendum came after the approval is unknown.",
                evidence=_cite(issued.evidence, cited, approval.evidence),
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"The review date of revision {rev} of {number} could not be read.",
                    evidence_needed=f"A legible copy of every review stamp on revision {rev} "
                    f"of {number}, showing its date.",
                ),
            )
        evidence = _cite(issued.evidence, cited, approval.evidence)
        if weighed.relevance is _Relevance.UNCLEAR:
            return self.unresolved(
                code="R7.relevance_unclear",
                detail=f"{name} ({issued.value}) was issued on or after the approval of "
                f"revision {rev} of {number} on {day}, and it {weighed.why}.",
                evidence=evidence,
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.ENGINEER_OF_RECORD,
                    reason=f"Whether addendum {label} affects the package is unclear.",
                    evidence_needed=f"The packages and attributes addendum {label} changes.",
                    question=f"Does addendum {label} apply to {ctx.records.package_id} "
                    f"({ctx.records.package_type.value})?",
                ),
            )
        if issued.value == day:
            return self.unresolved(
                code="R7.addendum_same_day",
                detail=f"{name}, issued on {day}, {weighed.why}; revision {rev} of {number} "
                "was approved the same day, so which came first is unknown.",
                evidence=evidence,
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.ENGINEER_OF_RECORD,
                    reason=f"Addendum {label} and the approval are dated the same day.",
                    evidence_needed=f"Confirmation that the review of revision {rev} of "
                    f"{number} accounted for addendum {label}, or a new review.",
                    question=f"Did the review of revision {rev} of {number} on {day} account "
                    f"for addendum {label}?",
                ),
            )
        return self.failed(
            code="R7.addendum_after_approval",
            detail=f"{name}, issued on {issued.value}, {weighed.why}; it came after revision "
            f"{rev} of {number} was approved on {day}, so the submittal must be reviewed "
            "again against it.",
            evidence=evidence,
            subject=subject,
            inputs=inputs,
            handoff=HandoffHint(
                role=Role.ENGINEER_OF_RECORD,
                reason=f"Addendum {label} was issued after the approval and affects the package.",
                evidence_needed=f"A review of revision {rev} of {number} against addendum "
                f"{label}, or a revised submittal that meets it.",
                question=f"Does revision {rev} of {number} meet addendum {label}?",
            ),
        )
