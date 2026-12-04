"""``resolve_controlling_records`` (SPEC §5, tool 2): which PO and submittal revisions control.

**Purchase order.** Revisions of the package's PO are ordered by
:func:`~releasegate_rules.revisions.order_revisions`. The *latest* revision is the last
in that order. The *controlling* revision is the latest one that was executed (SPEC
§4.2: "the latest executed revision supersedes earlier ones"). When the latest revision
is unsigned, the controlling revision is an earlier one and R1 fails; when its execution
status could not be read, the answer is ambiguous. Revisions dated after ``as_of`` are
not known yet and are left out.

**Submittal.** The *latest* revision is the last in order. The *reviewed* revision is
the latest one with a stamp naming it; a stamp counts only for the revision it names
(SPEC §4.5). When a later revision exists without a review, the approval belongs to a
superseded revision (adversarial case 4) and R2 fails.

**Precedence.** The project's contract order of precedence (policy ``precedence``) is
reported with a citation, so later tools can say which document governs a conflict.

Nothing here is guessed: two documents with the same revision label, labels and dates
that disagree, two PO numbers for one package, or an unreadable execution status leave
the answer ``ambiguous``, and the readiness rules turn that into ``needs_human``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.enums import DocType
from releasegate_core.evidence import Evidence
from releasegate_core.policy import Policy
from releasegate_core.records import (
    PackageRecords,
    PoRevision,
    PoStatus,
    Stamp,
    SubmittalRevision,
)
from releasegate_rules.revisions import (
    OrderBasis,
    RevisionKey,
    RevisionOrder,
    normalize_label,
    order_revisions,
    same_revision,
)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ResolutionStatus(StrEnum):
    RESOLVED = "resolved"
    AMBIGUOUS = "ambiguous"
    """The documents allow more than one answer; a person must decide."""
    MISSING = "missing"
    """No revision of this kind is on file."""


class Ambiguity(_Model):
    code: str
    detail: str
    evidence: list[Evidence] = Field(default_factory=list[Evidence])
    question: str
    """What to ask the person who can settle it."""


class RevisionRef(_Model):
    doc_id: str
    revision: str
    revision_date: date | None = None
    evidence: Evidence


class PoResolution(_Model):
    status: ResolutionStatus
    po_number: str | None = None
    latest: PoRevision | None = None
    """The newest revision on file, executed or not."""
    controlling: PoRevision | None = None
    """The newest executed revision: the one the supplier is bound by."""
    superseded: list[RevisionRef] = Field(default_factory=list[RevisionRef])
    """Revisions older than ``latest``, oldest first."""
    basis: OrderBasis | None = None
    ambiguities: list[Ambiguity] = Field(default_factory=list[Ambiguity])

    @property
    def latest_is_executed(self) -> bool | None:
        if self.latest is None or self.latest.executed is None:
            return None
        return self.latest.executed.value

    @property
    def stopped(self) -> PoStatus | None:
        """``on_hold`` or ``cancelled`` when the latest revision says so."""
        if self.latest is None or self.latest.status is None:
            return None
        status = self.latest.status.value
        return None if status is PoStatus.ACTIVE else status


class SubmittalResolution(_Model):
    status: ResolutionStatus
    submittal_number: str | None = None
    latest: SubmittalRevision | None = None
    reviewed: SubmittalRevision | None = None
    """The newest revision that a stamp names."""
    stamps: list[Stamp] = Field(default_factory=list[Stamp])
    """Stamps naming the reviewed revision."""
    superseded_without_review: bool = False
    """A revision newer than the reviewed one exists and has no review."""
    superseded: list[RevisionRef] = Field(default_factory=list[RevisionRef])
    basis: OrderBasis | None = None
    ambiguities: list[Ambiguity] = Field(default_factory=list[Ambiguity])


class ControllingRecords(_Model):
    """Output of tool 2 for one package as of one moment."""

    project_id: str
    package_id: str
    as_of: AwareDatetime
    po: PoResolution
    submittal: SubmittalResolution
    precedence: list[DocType]
    precedence_evidence: Evidence
    """The policy line that sets the contract order of precedence."""

    @property
    def status(self) -> ResolutionStatus:
        statuses = {self.po.status, self.submittal.status}
        for status in (ResolutionStatus.AMBIGUOUS, ResolutionStatus.MISSING):
            if status in statuses:
                return status
        return ResolutionStatus.RESOLVED

    @property
    def ambiguities(self) -> list[Ambiguity]:
        return [*self.po.ambiguities, *self.submittal.ambiguities]


def _ref(record: PoRevision | SubmittalRevision) -> RevisionRef:
    return RevisionRef(
        doc_id=record.doc_id,
        revision=record.revision.value,
        revision_date=record.revision_date.value if record.revision_date else None,
        evidence=record.revision.evidence,
    )


def _known(day: date | None, as_of: date) -> bool:
    return day is None or day <= as_of


def _problems(order: RevisionOrder, question: str) -> list[Ambiguity]:
    return [
        Ambiguity(
            code=problem.code,
            detail=problem.detail,
            evidence=list(problem.evidence),
            question=question,
        )
        for problem in order.problems
    ]


def _po_keys(revisions: Sequence[PoRevision]) -> list[RevisionKey]:
    return [
        RevisionKey(
            index=i,
            label=r.revision.value,
            evidence=r.revision.evidence,
            revision_date=r.revision_date.value if r.revision_date else None,
            supersedes=r.supersedes.value if r.supersedes else None,
        )
        for i, r in enumerate(revisions)
    ]


def resolve_po(records: PackageRecords, as_of: date) -> PoResolution:
    known = [
        r
        for r in records.po_revisions
        if _known(r.revision_date.value if r.revision_date else None, as_of)
    ]
    if not known:
        return PoResolution(status=ResolutionStatus.MISSING)
    numbers: dict[str, list[PoRevision]] = {}
    for revision in known:
        numbers.setdefault(" ".join(revision.po_number.value.upper().split()), []).append(revision)
    active = {
        number: revs
        for number, revs in numbers.items()
        if not all(r.status is not None and r.status.value is PoStatus.CANCELLED for r in revs)
    }
    if len(active) > 1:
        return PoResolution(
            status=ResolutionStatus.AMBIGUOUS,
            ambiguities=[
                Ambiguity(
                    code="several_purchase_orders",
                    detail="the package has more than one live purchase order: "
                    + ", ".join(sorted(active)),
                    evidence=[revs[0].po_number.evidence for revs in active.values()],
                    question="Which purchase order governs this package?",
                )
            ],
        )
    po_number, revisions = next(iter(active.items())) if active else next(iter(numbers.items()))
    order = order_revisions(_po_keys(revisions))
    ambiguities = _problems(
        order, f"Which revision of {po_number} is current, and when was each issued?"
    )
    if not order.order:
        return PoResolution(
            status=ResolutionStatus.AMBIGUOUS, po_number=po_number, ambiguities=ambiguities
        )
    ordered = [revisions[i] for i in order.order]
    latest = ordered[-1]
    controlling = next(
        (r for r in reversed(ordered) if r.executed is not None and r.executed.value), None
    )
    if latest.executed is None:
        ambiguities.append(
            Ambiguity(
                code="execution_unknown",
                detail=f"whether revision {latest.revision.value} of {po_number} is signed "
                "could not be read",
                evidence=[latest.revision.evidence],
                question=f"Is revision {latest.revision.value} of {po_number} signed by "
                "both parties? Please send the executed copy.",
            )
        )
    return PoResolution(
        status=ResolutionStatus.AMBIGUOUS if ambiguities else ResolutionStatus.RESOLVED,
        po_number=po_number,
        latest=latest,
        controlling=controlling,
        superseded=[_ref(r) for r in ordered[:-1]],
        basis=order.basis,
        ambiguities=ambiguities,
    )


def _stamps_for(revision: SubmittalRevision, stamps: Sequence[Stamp]) -> list[Stamp]:
    return [
        stamp
        for stamp in stamps
        if stamp.applies_to_revision is not None
        and same_revision(stamp.applies_to_revision.value, revision.revision.value)
        and (
            stamp.submittal_number is None
            or " ".join(stamp.submittal_number.value.split())
            == " ".join(revision.submittal_number.value.split())
        )
    ]


def resolve_submittal(records: PackageRecords, as_of: date) -> SubmittalResolution:
    known = [
        r
        for r in records.submittal_revisions
        if _known(r.revision_date.value if r.revision_date else None, as_of)
    ]
    if not known:
        return SubmittalResolution(status=ResolutionStatus.MISSING)
    numbers = {" ".join(r.submittal_number.value.split()) for r in known}
    if len(numbers) > 1:
        return SubmittalResolution(
            status=ResolutionStatus.AMBIGUOUS,
            ambiguities=[
                Ambiguity(
                    code="several_submittals",
                    detail="the package has more than one submittal number: "
                    + ", ".join(sorted(numbers)),
                    evidence=[r.submittal_number.evidence for r in known],
                    question="Which submittal covers the release of this package?",
                )
            ],
        )
    number = numbers.pop()
    keys = [
        RevisionKey(
            index=i,
            label=r.revision.value,
            evidence=r.revision.evidence,
            revision_date=r.revision_date.value if r.revision_date else None,
        )
        for i, r in enumerate(known)
    ]
    order = order_revisions(keys)
    ambiguities = _problems(order, f"Which revision of submittal {number} is current?")
    if not order.order:
        return SubmittalResolution(
            status=ResolutionStatus.AMBIGUOUS, submittal_number=number, ambiguities=ambiguities
        )
    ordered = [known[i] for i in order.order]
    stamps = [
        s for s in records.stamps if _known(s.stamp_date.value if s.stamp_date else None, as_of)
    ]
    unplaced = [
        s
        for s in stamps
        if s.applies_to_revision is None
        or normalize_label(s.applies_to_revision.value) is None
        or not any(_stamps_for(r, [s]) for r in ordered)
    ]
    for stamp in unplaced:
        named = stamp.applies_to_revision.value if stamp.applies_to_revision else None
        ambiguities.append(
            Ambiguity(
                code="stamp_revision_unknown",
                detail="a review stamp does not name a revision on file"
                + (f" (it names {named!r})" if named else ""),
                evidence=[stamp.applies_to_revision.evidence] if stamp.applies_to_revision else [],
                question=f"Which revision of submittal {number} does the stamp in "
                f"{stamp.doc_id} apply to?",
            )
        )
    reviewed = next((r for r in reversed(ordered) if _stamps_for(r, stamps)), None)
    latest = ordered[-1]
    return SubmittalResolution(
        status=ResolutionStatus.AMBIGUOUS if ambiguities else ResolutionStatus.RESOLVED,
        submittal_number=number,
        latest=latest,
        reviewed=reviewed,
        stamps=_stamps_for(reviewed, stamps) if reviewed is not None else [],
        superseded_without_review=reviewed is not None and reviewed is not latest,
        superseded=[_ref(r) for r in ordered[:-1]],
        basis=order.basis,
        ambiguities=ambiguities,
    )


def resolve_controlling_records(records: PackageRecords, policy: Policy) -> ControllingRecords:
    """Tool 2 for one package, deciding only from the records known as of ``records.as_of``."""
    as_of = records.as_of.astimezone(policy.zone).date()
    precedence = list(policy.precedence)
    return ControllingRecords(
        project_id=records.project_id,
        package_id=records.package_id,
        as_of=records.as_of,
        po=resolve_po(records, as_of),
        submittal=resolve_submittal(records, as_of),
        precedence=precedence,
        precedence_evidence=policy.cite(
            "precedence", "precedence: [" + ", ".join(p.value for p in precedence) + "]"
        ),
    )


__all__ = [
    "Ambiguity",
    "ControllingRecords",
    "PoResolution",
    "ResolutionStatus",
    "RevisionRef",
    "SubmittalResolution",
    "resolve_controlling_records",
    "resolve_po",
    "resolve_submittal",
]
