"""``track_review_notes`` (SPEC §5, tool 5): is every release-blocking review note closed?

**Which notes.** Notes on the reviewed submittal revision (tool 2) are tracked. Notes on
an earlier revision are ``superseded``: the resubmittal answered them, and its own
review decides. A note whose revision is not stated cannot be placed, so a blocking one
stays ``unclear``.

**Blocking.** The project policy decides, never a model (SPEC §4.6):
- a policy keyword in the note text decides first;
- then the note's category, blocking or non-blocking;
- a note with no printed category takes one from its wording, through a fixed list of
  cues (``"revision cloud"`` is editorial, ``"breaker"`` is a rating). Every category
  the wording names counts, so one blocking or unlisted category blocks the note;
- a note with no known category blocks.

A note the extractor already marked blocking stays blocking. The basis of every decision
is reported.

**Lifecycle.** A note is ``open`` until a response closes it. Responses are emails,
revised sheets or RFI answers, matched by note number, revision and submittal number.
A response counts only when all of these hold:
- it is dated on or after the review day and no later than ``as_of``;
- it says the note is closed;
- it covers the whole note;
- its author held a closure role (policy ``notes.closure_roles``, by default the
  engineer of record) on that date, through the authority matrix or a delegation, as
  :func:`~releasegate_rules.authority.check_act` decides.

The latest valid response decides, so a note reopened after a closure is ``open`` again.
A closure by anyone else does not close the note. A response whose wording, coverage,
date order or author authority cannot be settled leaves the note ``unclear``.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.enums import (
    AuthorityAction,
    EnvelopeStatus,
    PackageType,
    Role,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.policy import Policy
from releasegate_core.records import NoteClosure, PackageRecords, ReviewNote
from releasegate_rules.authority import Act, ActKind, AuthorityCheck, Verdict, check_act
from releasegate_rules.controlling import ControllingRecords
from releasegate_rules.revisions import normalize_label, same_revision


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NoteStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    SUPERSEDED = "superseded"
    """On an earlier revision that a later, reviewed revision replaced."""
    UNCLEAR = "unclear"


class ResponseUse(StrEnum):
    CLOSES = "closes"
    KEEPS_OPEN = "keeps_open"
    REJECTED = "rejected"
    """Does not count: wrong author, partial, dated before the review or after as_of."""
    UNCLEAR = "unclear"


class Response(_Model):
    """One response weighed against one note."""

    doc_id: str
    use: ResponseUse
    day: date | None = None
    by: str | None = None
    reason: str
    evidence: list[Evidence] = Field(default_factory=list[Evidence])
    authority: AuthorityCheck | None = None


class TrackedNote(_Model):
    doc_id: str
    revision: str | None
    note_number: str
    text: str
    category: str | None
    blocking: bool
    blocking_basis: str
    status: NoteStatus
    responses: list[Response] = Field(default_factory=list[Response])
    detail: str
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class NotesResult(_Model):
    """Output of tool 5 for one package as of one moment."""

    project_id: str
    package_id: str
    package_type: PackageType
    as_of: AwareDatetime
    reviewed_revision: str | None = None
    reviewed_on: date | None = None
    review_evidence: list[Evidence] = Field(default_factory=list[Evidence])
    notes: list[TrackedNote] = Field(default_factory=list[TrackedNote])
    problems: list[str] = Field(default_factory=list[str])

    @property
    def current(self) -> list[TrackedNote]:
        return [n for n in self.notes if n.status is not NoteStatus.SUPERSEDED]

    @property
    def blocking_open(self) -> list[TrackedNote]:
        return [n for n in self.current if n.blocking and n.status is NoteStatus.OPEN]

    @property
    def blocking_unclear(self) -> list[TrackedNote]:
        return [n for n in self.current if n.blocking and n.status is NoteStatus.UNCLEAR]

    @property
    def status(self) -> RuleStatus:
        """The R4 answer: every release-blocking note on the reviewed revision closed."""
        if self.blocking_open:
            return RuleStatus.FAIL
        if self.reviewed_revision is None or self.blocking_unclear:
            return RuleStatus.UNRESOLVED
        return RuleStatus.PASS


# --- Blocking ------------------------------------------------------------------------

_CATEGORY_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "safety",
        (
            "arc flash",
            "arc-flash",
            "interlock",
            "interlocks",
            "grounding",
            "earthing",
            "ground fault",
            "safety",
            "barrier",
            "barriers",
        ),
    ),
    ("code", ("nec", "nfpa", "iec", "ul", "listing", "listed", "code")),
    (
        "rating",
        (
            "rating",
            "ratings",
            "rated",
            "kaic",
            "ka",
            "sccr",
            "interrupting",
            "withstand",
            "ampacity",
            "trip",
            "breaker",
            "breakers",
            "fuse",
            "fuses",
            "voltage",
            "kv",
            "kva",
            "mva",
            "impedance",
            "amp",
            "amps",
            "ampere",
            "amperes",
            "bus",
            "busbar",
            "frame",
            "short circuit",
        ),
    ),
    (
        "configuration",
        (
            "one-line",
            "one line",
            "single line",
            "single-line",
            "bypass",
            "arrangement",
            "configuration",
            "section",
            "sections",
            "feeder",
            "feeders",
            "incoming",
            "outgoing",
            "transfer",
            "cable entry",
            "top entry",
            "bottom entry",
            "tie",
        ),
    ),
    (
        "coordination",
        ("coordination", "coordinate", "selectivity", "protection settings", "relay settings"),
    ),
    (
        "dimensional",
        (
            "length",
            "width",
            "depth",
            "height",
            "dimension",
            "dimensions",
            "dimensional",
            "footprint",
            "mm",
            "lineup",
        ),
    ),
    (
        "documentation",
        (
            "o&m",
            "manual",
            "manuals",
            "data sheet",
            "datasheet",
            "documentation",
            "test report",
            "certificate",
            "certificates",
            "warranty",
        ),
    ),
    (
        "editorial",
        (
            "revision cloud",
            "typo",
            "typos",
            "spelling",
            "misspelled",
            "title block",
            "editorial",
            "font",
        ),
    ),
    ("nameplate", ("nameplate", "nameplates")),
)
"""Wording that names a note's category when the document prints none. Fixed in code, so
the same words always give the same category; the policy still decides what it means."""

_TOKEN = re.compile(r"[a-z0-9]+(?:[&-][a-z0-9]+)*")


def inferred_categories(text: str) -> list[tuple[str, str]]:
    """Every category whose cue the note's wording uses, with the first cue found."""
    lowered = " ".join(text.lower().split())
    tokens = set(_TOKEN.findall(lowered))
    found: list[tuple[str, str]] = []
    for category, cues in _CATEGORY_CUES:
        for cue in cues:
            hit = (
                re.search(rf"(?<![a-z0-9]){re.escape(cue)}(?![a-z0-9])", lowered)
                if " " in cue
                else cue in tokens
            )
            if hit:
                found.append((category, cue))
                break
    return found


def classify(note: ReviewNote, policy: Policy) -> tuple[bool, str]:
    """Whether the policy makes ``note`` release-blocking, and the policy rule that did."""
    rules = policy.notes
    words = set(re.findall(r"[a-z0-9]+", note.text.value.lower()))
    text = " ".join(note.text.value.lower().split())

    def named(keyword: str) -> bool:
        keyword = " ".join(keyword.lower().split())
        return keyword in words if " " not in keyword else keyword in text

    hit = sorted(k for k in rules.blocking_keywords if named(k))
    if hit:
        return True, f"notes.blocking_keywords: {hit[0]}"
    category = note.category.lower().strip() if note.category else None
    if category in rules.categories.blocking:
        return True, f"notes.categories.blocking: {category}"
    soft = sorted(k for k in rules.non_blocking_keywords if named(k))
    if note.blocking:
        return True, f"marked release-blocking on extraction ({note.classification_basis})"
    if soft:
        return False, f"notes.non_blocking_keywords: {soft[0]}"
    if category in rules.categories.non_blocking:
        return False, f"notes.categories.non_blocking: {category}"
    if category is None:
        inferred = inferred_categories(note.text.value)
        for name, cue in inferred:
            if name in rules.categories.blocking:
                return True, (
                    f"notes.categories.blocking: {name} "
                    f"(no category printed; inferred from {cue!r})"
                )
            if name not in rules.categories.non_blocking:
                return True, (
                    f"notes.unknown_category_blocks (category {name!r} inferred from {cue!r})"
                )
        if inferred:
            name, cue = inferred[0]
            return False, (
                f"notes.categories.non_blocking: {name} "
                f"(no category printed; inferred from {cue!r})"
            )
    shown = f"category {category!r}" if category else "no category"
    return True, f"notes.unknown_category_blocks ({shown})"


# --- Responses -----------------------------------------------------------------------


def _number(text: str) -> str:
    """``"Comment 1"``, ``"#1"`` and ``"1."`` all name note ``"1"``."""
    digits = re.findall(r"\d+[a-z]?", text.lower())
    return digits[-1] if digits else " ".join(text.lower().split())


def _same_submittal(a: str | None, b: str | None) -> bool:
    return a is None or b is None or " ".join(a.split()) == " ".join(b.split())


def _answers(closure: NoteClosure, note: ReviewNote) -> bool:
    if _number(note.note_number) not in {_number(n) for n in closure.note_numbers}:
        return False
    if not _same_submittal(closure.submittal_number, note.submittal_number):
        return False
    if closure.revision is not None and note.revision is not None:
        return same_revision(closure.revision, note.revision)
    return True


def _closure_day(closure: NoteClosure, policy: Policy) -> date | None:
    if closure.closure_date is not None:
        return closure.closure_date.value
    if closure.closed_at is not None:
        return closure.closed_at.value.astimezone(policy.zone).date()
    return None


def _cited(closure: NoteClosure) -> list[Evidence]:
    parts = (closure.statement, closure.closed_by, closure.closure_date, closure.closed_at)
    return [p.evidence for p in parts if p is not None]


def _weigh(
    closure: NoteClosure,
    reviewed_on: date | None,
    as_of: date,
    records: PackageRecords,
    policy: Policy,
    value: Decimal | None,
) -> Response:
    day = _closure_day(closure, policy)
    by = closure.closed_by.value if closure.closed_by else None
    cited = _cited(closure)

    def respond(
        use: ResponseUse,
        reason: str,
        check: AuthorityCheck | None = None,
        extra: Sequence[Evidence] = (),
    ) -> Response:
        evidence = [*cited, *[e for e in extra if e not in cited]]
        return Response(
            doc_id=closure.doc_id,
            day=day,
            by=by,
            use=use,
            reason=reason,
            authority=check,
            evidence=evidence,
        )

    if day is not None and day > as_of:
        return respond(ResponseUse.REJECTED, f"dated {day}, after as_of")
    if day is not None and reviewed_on is not None and day < reviewed_on:
        return respond(ResponseUse.REJECTED, f"dated {day}, before the review on {reviewed_on}")
    if closure.closes is False:
        who = f" by {by}" if by else ""
        return respond(ResponseUse.KEEPS_OPEN, f"says the note is still open{who}")
    if closure.closes is None:
        return respond(ResponseUse.UNCLEAR, "does not say clearly whether the note is closed")
    if closure.full_coverage is False:
        return respond(ResponseUse.REJECTED, "addresses only part of the note")
    if closure.full_coverage is None and len(closure.note_numbers) != 1:
        return respond(
            ResponseUse.UNCLEAR, "answers several notes without saying each is fully resolved"
        )
    act = Act(
        kind=ActKind.NOTE_CLOSURE,
        action=AuthorityAction.APPROVE_SUBMITTAL,
        doc_id=closure.doc_id,
        signer=by,
        signer_evidence=closure.closed_by.evidence if closure.closed_by else None,
        printed_role=closure.closer_role.value if closure.closer_role else None,
        day=day,
        day_evidence=(
            closure.closure_date.evidence
            if closure.closure_date
            else closure.closed_at.evidence
            if closure.closed_at
            else None
        ),
        package_type=records.package_type,
        value=value,
    )
    check = check_act(act, records, policy)
    allowed = policy.notes.closure_roles
    names = " or ".join(r.value.replace("_", " ") for r in allowed)
    fit = [p for p in check.paths if p.verdict is Verdict.AUTHORIZED and p.role in allowed]
    maybe = [
        p
        for p in check.paths
        if p.verdict is Verdict.UNKNOWN and (p.role is None or p.role in allowed)
    ]
    if check.verdict is Verdict.UNKNOWN or (not fit and maybe):
        return respond(
            ResponseUse.UNCLEAR,
            f"the closer's authority could not be confirmed: {check.detail}",
            check,
        )
    if not fit:
        held = (
            f"{by} held authority only as {check.role.value.replace('_', ' ')}"
            if check.verdict is Verdict.AUTHORIZED and check.role
            else check.detail
        )
        return respond(
            ResponseUse.REJECTED,
            f"{held}; only the {names} may close a release-blocking note",
            check,
        )
    if day is None:
        return respond(ResponseUse.UNCLEAR, "the closure is undated", check)
    role = fit[0].role.value.replace("_", " ") if fit[0].role else "an unstated role"
    grants = [e for p in fit for e in p.evidence]
    return respond(ResponseUse.CLOSES, f"closed by {by} on {day} as {role}", check, grants)


def _status(responses: Sequence[Response]) -> tuple[NoteStatus, str]:
    counted = [r for r in responses if r.use is not ResponseUse.REJECTED]
    if not counted:
        rejected = "; ".join(f"{r.doc_id} {r.reason}" for r in responses)
        return NoteStatus.OPEN, ("no valid closure: " + rejected) if rejected else "no response"
    undated = any(r.day is None for r in counted)
    if undated and len({r.use for r in counted}) > 1:
        return NoteStatus.UNCLEAR, "responses disagree and are not all dated: " + "; ".join(
            f"{r.doc_id} {r.reason}" for r in counted
        )
    days = [r.day for r in counted if r.day is not None]
    latest = [r for r in counted if r.day == max(days)] if days and not undated else counted
    uses = {r.use for r in latest}
    if len(uses) > 1:
        return NoteStatus.UNCLEAR, "responses on the same day disagree: " + "; ".join(
            f"{r.doc_id} {r.reason}" for r in latest
        )
    last = latest[0]
    match last.use:
        case ResponseUse.CLOSES:
            return NoteStatus.CLOSED, f"{last.doc_id}: {last.reason}"
        case ResponseUse.KEEPS_OPEN:
            return NoteStatus.OPEN, f"{last.doc_id} {last.reason}"
        case _:
            return NoteStatus.UNCLEAR, f"{last.doc_id} {last.reason}"


# --- Tool 5 --------------------------------------------------------------------------


def _review_day(controlling: ControllingRecords) -> tuple[date | None, list[Evidence]]:
    dated = [s.stamp_date for s in controlling.submittal.stamps if s.stamp_date is not None]
    if not dated:
        return None, []
    first = min(dated, key=lambda g: g.value)
    return first.value, [first.evidence]


def _order_value(controlling: ControllingRecords) -> Decimal | None:
    for revision in (controlling.po.controlling, controlling.po.latest):
        if revision is not None and revision.total_value is not None:
            return revision.total_value.value
    return None


def _placement(
    note: ReviewNote, reviewed: str | None, order: Sequence[str]
) -> tuple[bool | None, str]:
    """``True`` on the reviewed revision, ``False`` on an earlier one, ``None`` if unknown."""
    if reviewed is None:
        return None, "no reviewed revision"
    if note.revision is None:
        return None, "the note does not say which revision it is on"
    if same_revision(note.revision, reviewed):
        return True, ""
    if any(same_revision(note.revision, r) for r in order):
        return False, ""
    return None, f"revision {note.revision} is not a revision on file"


def track_review_notes(
    records: PackageRecords, controlling: ControllingRecords, policy: Policy
) -> NotesResult:
    """Tool 5 for one package: each note, whether it blocks, and whether it is closed."""
    reviewed = controlling.submittal.reviewed
    reviewed_label = reviewed.revision.value if reviewed else None
    reviewed_on, review_evidence = _review_day(controlling)
    order = [r.revision for r in controlling.submittal.superseded]
    cut = next(
        (i for i, r in enumerate(order) if reviewed_label and same_revision(r, reviewed_label)),
        len(order),
    )
    earlier = order[:cut]
    as_of = records.as_of.astimezone(policy.zone).date()
    value = _order_value(controlling)
    problems: list[str] = []
    if reviewed is None:
        problems.append("no submittal revision has a review stamp, so no notes are in force")
    tracked: list[TrackedNote] = []
    for note in records.review_notes:
        if not _same_submittal(note.submittal_number, controlling.submittal.submittal_number):
            continue
        blocking, basis = classify(note, policy)
        placed, why = _placement(note, reviewed_label, earlier)
        responses = [
            _weigh(c, reviewed_on, as_of, records, policy, value)
            for c in records.note_closures
            if _answers(c, note)
        ]
        if placed is False:
            status, detail = NoteStatus.SUPERSEDED, f"on revision {note.revision}, superseded"
        elif placed is None:
            status, detail = NoteStatus.UNCLEAR, why
        else:
            status, detail = _status(responses)
        cited = [note.text.evidence]
        for response in responses:
            if response.use is not ResponseUse.REJECTED or status is NoteStatus.OPEN:
                cited += [e for e in response.evidence if e not in cited]
        kind = "release-blocking" if blocking else "non-blocking"
        tracked.append(
            TrackedNote(
                doc_id=note.doc_id,
                revision=note.revision,
                note_number=note.note_number,
                text=note.text.value,
                category=note.category,
                blocking=blocking,
                blocking_basis=basis,
                status=status,
                responses=responses,
                detail=f"Note {note.note_number} ({kind}, {basis}) is {status.value}: {detail}",
                evidence=cited,
            )
        )
    return NotesResult(
        project_id=records.project_id,
        package_id=records.package_id,
        package_type=records.package_type,
        as_of=records.as_of,
        reviewed_revision=reviewed_label,
        reviewed_on=reviewed_on,
        review_evidence=review_evidence,
        notes=tracked,
        problems=problems,
    )


# --- Envelope -------------------------------------------------------------------------

_BLOCKING_STATUS = {
    NoteStatus.CLOSED: RuleStatus.PASS,
    NoteStatus.OPEN: RuleStatus.FAIL,
    NoteStatus.UNCLEAR: RuleStatus.UNRESOLVED,
}


def _findings(result: NotesResult) -> list[Finding]:
    findings: list[Finding] = []
    for note in result.current:
        status = _BLOCKING_STATUS[note.status] if note.blocking else RuleStatus.PASS
        findings.append(
            Finding(
                rule=f"notes.{note.revision or 'unplaced'}.{normalize_label(note.note_number)}",
                status=status,
                code=f"notes.{'blocking' if note.blocking else 'non_blocking'}.{note.status.value}",
                detail=note.detail + ("" if note.blocking else "; it does not block release"),
                evidence=note.evidence,
            )
        )
    if result.reviewed_revision is None:
        findings.append(
            Finding(
                rule="notes",
                status=RuleStatus.UNRESOLVED,
                code="notes.no_review",
                detail="; ".join(result.problems),
            )
        )
    elif not result.current and result.review_evidence:
        findings.append(
            Finding(
                rule="notes",
                status=RuleStatus.PASS,
                code="notes.none",
                detail=f"revision {result.reviewed_revision} has no review notes",
                evidence=result.review_evidence,
            )
        )
    return findings


def _handoffs(result: NotesResult, policy: Policy) -> list[Handoff]:
    closer = policy.notes.closure_roles[0]
    handoffs: list[Handoff] = []
    for note in result.blocking_open:
        handoffs.append(
            Handoff(
                role=closer,
                reason=note.detail,
                evidence_needed=f"written confirmation from the "
                f"{closer.value.replace('_', ' ')} that note {note.note_number} on revision "
                f"{note.revision} is fully resolved, or a revised submittal",
                question=f"Is note {note.note_number} ({note.text!r}) resolved?",
                rule="R4",
            )
        )
    for note in result.blocking_unclear:
        handoffs.append(
            Handoff(
                role=closer,
                reason=note.detail,
                evidence_needed=f"a dated, signed statement that closes note "
                f"{note.note_number} in full, from a person in a closure role",
                question=f"Is note {note.note_number} ({note.text!r}) closed, and by whom?",
                rule="R4",
            )
        )
    if result.reviewed_revision is None:
        handoffs.append(
            Handoff(
                role=Role.DOCUMENT_CONTROLLER,
                reason="; ".join(result.problems),
                evidence_needed="the stamped submittal and its review notes",
                rule="R4",
            )
        )
    return handoffs


def notes_envelope(
    result: NotesResult, policy: Policy, *, run_id: str, synthetic_data: bool
) -> Envelope:
    """Tool 5's ``releasegate/1.0`` envelope: ``ok`` when every release-blocking note is
    decided (closed or open), ``needs_human`` when any is unclear."""
    findings = _findings(result)
    handoffs = _handoffs(result, policy)
    decided = not any(f.status is RuleStatus.UNRESOLVED for f in findings)
    blocking = [n for n in result.current if n.blocking]
    match result.status:
        case RuleStatus.PASS:
            summary = (
                f"All {len(blocking)} release-blocking notes on revision "
                f"{result.reviewed_revision} are closed."
                if blocking
                else f"No release-blocking notes on revision {result.reviewed_revision}."
            )
        case RuleStatus.FAIL:
            summary = "Open release-blocking notes: " + "; ".join(
                n.detail for n in result.blocking_open
            )
        case RuleStatus.UNRESOLVED:
            summary = "Review notes need a person: " + "; ".join(h.reason for h in handoffs)
    return Envelope(
        tool=ToolName.TRACK_REVIEW_NOTES,
        run_id=run_id,
        as_of=result.as_of,
        project_id=result.project_id,
        package_id=result.package_id,
        synthetic_data=synthetic_data,
        status=EnvelopeStatus.OK if decided else EnvelopeStatus.NEEDS_HUMAN,
        confidence=1.0 if decided else 0.0,
        confidence_basis=["deterministic_rules", "policy_classification"]
        if decided
        else ["abstained"],
        summary=summary,
        findings=findings,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result=result.model_dump(mode="json"),
    )


__all__ = [
    "NoteStatus",
    "NotesResult",
    "Response",
    "ResponseUse",
    "TrackedNote",
    "classify",
    "notes_envelope",
    "track_review_notes",
]
