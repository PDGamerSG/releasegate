"""R4: the release-blocking review notes on the reviewed revision are closed (SPEC §6).

Tool 5 (``track_review_notes``) decides, under the project policy, whether each note
blocks release and whether a response from someone in a closure role closed it in full.
R4 reports one result per note on the reviewed revision. Notes on an earlier revision
are superseded by the resubmittal, whose own review R2 and R3 check.

**Fails** when a release-blocking note is open: nothing closes it, the latest reply says
it is still open (adversarial case 3), or the only closure came from someone outside
the policy's closure roles.

**Unresolved** when no revision has a review stamp; when the review is Approved as Noted
but no notes for it are on file; when a blocking note cannot be placed on a revision;
when a closure's wording, coverage or date order is unclear, or the closer's authority
cannot be confirmed; or when the note text or the closing response was read below the
policy's OCR threshold.

**Passes** for each blocking note closed by an authorized closer, for each note the
policy makes non-blocking (citing the policy line), and for a reviewed revision without
notes whose stamp does not call for any.
"""

from __future__ import annotations

from datetime import date

from releasegate_core.enums import Disposition, Role, RuleId
from releasegate_core.evidence import Evidence
from releasegate_core.records import ReviewNote
from releasegate_rules.checks.inputs import (
    controlling_records,
    low_confidence,
    review_notes,
    unconfirmed_authority,
)
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import SubmittalResolution
from releasegate_rules.notes import NotesResult, NoteStatus, Response, ResponseUse, TrackedNote
from releasegate_rules.result import HandoffHint, NonEmptyEvidence, RuleResult, collect_evidence
from releasegate_rules.revisions import same_revision
from releasegate_rules.rule import Rule


def _words(role: Role) -> str:
    return role.value.replace("_", " ")


def _policy_line(basis: str, ctx: RuleContext) -> list[Evidence]:
    """The policy setting a blocking decision names, such as ``notes.categories.blocking``."""
    path = basis.split(":", 1)[0].split(" (", 1)[0].strip()
    if not path.startswith("notes."):
        return []
    try:
        _, cited = ctx.setting(path)
    except AttributeError:
        return []
    return [cited]


def _record(note: TrackedNote, ctx: RuleContext) -> ReviewNote | None:
    return next(
        (
            n
            for n in ctx.records.review_notes
            if n.doc_id == note.doc_id
            and n.note_number == note.note_number
            and n.revision == note.revision
        ),
        None,
    )


def _closure_confidence(response: Response, ctx: RuleContext) -> float:
    readings = [
        part.confidence
        for closure in ctx.records.note_closures
        if closure.doc_id == response.doc_id
        for part in (closure.statement, closure.closed_by, closure.closure_date, closure.closed_at)
        if part is not None
    ]
    return min(readings, default=1.0)


def _latest(responses: list[Response]) -> Response:
    dated = [r for r in responses if r.day is not None]
    return max(dated, key=lambda r: r.day or date.min) if dated else responses[-1]


class ReviewNotesClosed(Rule):
    id = RuleId.R4

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        notes = review_notes(ctx)
        sub = controlling_records(ctx).submittal
        number = sub.submittal_number or "the submittal"
        revision = notes.reviewed_revision
        if revision is None:
            return [
                self.unresolved(
                    code="R4.no_review",
                    detail=f"No review stamp names a revision of {number} on file, so no "
                    "review notes are in force.",
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"No review of {number} is on file.",
                        evidence_needed=f"The stamped review of the latest revision of {number} "
                        "and its review notes.",
                    ),
                )
            ]
        inputs = {
            "submittal_number": number,
            "reviewed_revision": revision,
            "reviewed_on": notes.reviewed_on.isoformat() if notes.reviewed_on else "unknown",
        }
        if not notes.current:
            return [self._without_notes(notes, sub, number, revision, inputs)]
        return [self._note(note, number, revision, inputs, ctx) for note in notes.current]

    def _without_notes(
        self,
        notes: NotesResult,
        sub: SubmittalResolution,
        number: str,
        revision: str,
        inputs: dict[str, str],
    ) -> RuleResult:
        stamps = [
            s
            for s in sub.stamps
            if s.applies_to_revision is not None
            and same_revision(s.applies_to_revision.value, revision)
        ]
        noted = [
            s.disposition.evidence
            for s in stamps
            if s.disposition is not None and s.disposition.value is Disposition.APPROVED_AS_NOTED
        ]
        if noted:
            return self.unresolved(
                code="R4.notes_missing",
                detail=f"Revision {revision} of {number} was approved as noted, but no review "
                "notes for it are on file.",
                evidence=noted,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"The notes issued with the review of revision {revision} of {number} "
                    "are not on file.",
                    evidence_needed=f"The review comments issued with the Approved as Noted "
                    f"stamp on revision {revision} of {number}.",
                    question=f"Which notes did the reviewer issue on revision {revision} of "
                    f"{number}?",
                ),
            )
        evidence = collect_evidence(
            notes.review_evidence,
            [s.applies_to_revision.evidence for s in stamps if s.applies_to_revision],
            [s.disposition.evidence for s in stamps if s.disposition],
        )
        if evidence is None:
            return self.unresolved(
                code="R4.review_uncited",
                detail=f"The review of revision {revision} of {number} could not be cited.",
                inputs=inputs,
            )
        superseded = sum(1 for n in notes.notes if n.status is NoteStatus.SUPERSEDED)
        earlier = (
            f"; the {superseded} notes on earlier revisions are superseded"
            if superseded > 1
            else "; the note on an earlier revision is superseded"
            if superseded
            else ""
        )
        return self.passed(
            code="R4.no_notes",
            detail=f"No review notes are on file for revision {revision} of {number}"
            f"{earlier}, and its review does not call for any.",
            evidence=evidence,
            inputs=inputs,
        )

    def _note(
        self,
        note: TrackedNote,
        number: str,
        revision: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult:
        placed = note.revision is not None and same_revision(note.revision, revision)
        where = f"On revision {revision} of {number}" if placed else f"In {note.doc_id}"
        detail = f"{where}, {note.detail[0].lower()}{note.detail[1:]}"
        subject = f"{note.doc_id}#{note.note_number}"
        name = f"note {note.note_number}" + (f" on revision {revision}" if placed else "")
        note_inputs = {
            **inputs,
            "note": note.note_number,
            "note_status": note.status.value,
            "blocking_basis": note.blocking_basis,
        }
        record = _record(note, ctx)
        if (
            note.status is not NoteStatus.CLOSED
            and record is not None
            and low_confidence(record.text.confidence, ctx)
        ):
            return self.unresolved(
                code="R4.note_low_confidence",
                detail=f"The text of {name} of {number} was read with confidence "
                f"{record.text.confidence:.2f}, below the policy threshold "
                f"{ctx.policy.confidence.min_ocr_confidence:.2f}, so whether it blocks release "
                "is not known.",
                evidence=(record.text.evidence,),
                subject=subject,
                inputs=note_inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"The text of {name} could not be read reliably.",
                    evidence_needed=f"A clear copy of the review comments in {note.doc_id}.",
                    question=f"What does {name} of {number} say?",
                ),
            )
        cited = collect_evidence(note.evidence, _policy_line(note.blocking_basis, ctx))
        if cited is None:
            return self.unresolved(
                code="R4.note_uncited",
                detail=f"{detail}; the note could not be cited.",
                subject=subject,
                inputs=note_inputs,
            )
        if not note.blocking:
            return self.passed(
                code="R4.note_not_blocking",
                detail=f"{detail}; it does not block release.",
                evidence=cited,
                subject=subject,
                inputs=note_inputs,
            )
        closer = ctx.policy.notes.closure_roles[0]
        match note.status:
            case NoteStatus.CLOSED:
                return self._closed(note, detail, cited, subject, note_inputs, ctx)
            case NoteStatus.OPEN:
                return self.failed(
                    code="R4.note_open",
                    detail=f"{detail}.",
                    evidence=cited,
                    subject=subject,
                    inputs=note_inputs,
                    handoff=HandoffHint(
                        role=closer,
                        reason=f"Release-blocking {name} of {number} is open.",
                        evidence_needed=f"Written confirmation from the {_words(closer)} that "
                        f"{name} is fully resolved, or a revised submittal.",
                        question=f"Is {name} ({note.text!r}) resolved?",
                    ),
                )
            case _:
                return self._unclear(note, placed, detail, cited, subject, note_inputs, name, ctx)

    def _closed(
        self,
        note: TrackedNote,
        detail: str,
        cited: NonEmptyEvidence,
        subject: str,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult:
        closing = [r for r in note.responses if r.use is ResponseUse.CLOSES]
        shaky = [r for r in closing if low_confidence(_closure_confidence(r, ctx), ctx)]
        if shaky:
            docs = ", ".join(dict.fromkeys(r.doc_id for r in shaky))
            return self.unresolved(
                code="R4.closure_low_confidence",
                detail=f"{detail}; but the closure in {docs} was read below the policy "
                f"threshold {ctx.policy.confidence.min_ocr_confidence:.2f}.",
                evidence=cited,
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"The closure of note {note.note_number} could not be read reliably.",
                    evidence_needed=f"A clear copy or the native file of {docs}.",
                    question=f"Who closed note {note.note_number}, and on what date?",
                ),
            )
        return self.passed(
            code="R4.note_closed",
            detail=f"{detail}.",
            evidence=cited,
            subject=subject,
            inputs=inputs,
        )

    def _unclear(
        self,
        note: TrackedNote,
        placed: bool,
        detail: str,
        cited: NonEmptyEvidence,
        subject: str,
        inputs: dict[str, str],
        name: str,
        ctx: RuleContext,
    ) -> RuleResult:
        number = inputs["submittal_number"]
        if not placed:
            return self.unresolved(
                code="R4.note_unplaced",
                detail=f"{detail}.",
                evidence=cited,
                subject=subject,
                inputs=inputs,
                handoff=HandoffHint(
                    role=Role.DOCUMENT_CONTROLLER,
                    reason=f"Release-blocking {name} in {note.doc_id} cannot be placed on a "
                    f"revision of {number}.",
                    evidence_needed=f"The review comments page in {note.doc_id} that shows "
                    f"which revision {name} is on.",
                    question=f"Which revision of {number} is {name} in {note.doc_id} about?",
                ),
            )
        unsettled = [r for r in note.responses if r.use is ResponseUse.UNCLEAR and r.authority]
        check = _latest(unsettled).authority if unsettled else None
        if check is not None:
            return self.unresolved(
                code="R4.closer_authority_unknown",
                detail=f"{detail}.",
                evidence=cited,
                subject=subject,
                inputs=inputs,
                handoff=unconfirmed_authority(check),
            )
        closer = ctx.policy.notes.closure_roles[0]
        return self.unresolved(
            code="R4.closure_ambiguous",
            detail=f"{detail}.",
            evidence=cited,
            subject=subject,
            inputs=inputs,
            handoff=HandoffHint(
                role=closer,
                reason=f"Whether release-blocking {name} of {number} is closed is unclear.",
                evidence_needed=f"A dated, signed statement from the {_words(closer)} that "
                f"closes {name} in full.",
                question=f"Is {name} ({note.text!r}) closed, and by whom?",
            ),
        )
