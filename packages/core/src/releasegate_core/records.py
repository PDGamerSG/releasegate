"""Typed domain records: the contract between extraction and the decision engine.

Extractors in ``releasegate_docai`` and the schedule importers produce these records.
The tools in ``releasegate_rules`` and ``releasegate_schedule`` read them. Every value a
rule can decide on is a :class:`Grounded` value: the value, its unit when it has one, and
the evidence that prints it. A record never holds a decidable value without a citation.

A field the extractor could not read or could not ground is ``None``. Rules read ``None``
as missing evidence, which makes the rule ``unresolved``, never ``pass`` (AGENTS.md,
principle 2). Values an extractor dropped are kept as :class:`ExtractionIssue` entries,
so evidence completeness (R10) and confidence can account for them.

Attribute maps (``attributes``) are keyed by the attribute ``key`` of the release-critical
catalog (:mod:`releasegate_core.catalog`). Their values are the text exactly as printed;
normalization and comparison belong to the decision engine.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.enums import (
    AuthorityAction,
    ClockBasis,
    Disposition,
    DocType,
    ExtractionMethod,
    PackageType,
    Role,
    WeekType,
)
from releasegate_core.evidence import Evidence


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Grounded[T](_Record):
    """A value together with the citation that prints it.

    ``confidence`` carries reading quality only: 1.0 for a native text layer, the OCR or
    vision confidence otherwise, lowered when two extraction paths disagree. It is never
    a model's opinion of itself (AGENTS.md, principle 6).
    """

    value: T
    evidence: Evidence
    unit: str | None = None
    confidence: Annotated[float, Field(ge=0.0, le=1.0)] = 1.0


class Readability(StrEnum):
    """How well a stamp or a page region could be read."""

    CLEAR = "clear"
    DEGRADED = "degraded"
    """Read, but with OCR confidence below the policy threshold for some fields."""
    UNREADABLE = "unreadable"
    """Could not be read. Anything that depends on it is ``unresolved``."""


class PoStatus(StrEnum):
    """Commercial state of a purchase order revision."""

    ACTIVE = "active"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"


class ClosureSource(StrEnum):
    """Kind of document that closes a review note (SPEC §4.6)."""

    EMAIL = "email"
    REVISED_SHEET = "revised_sheet"
    RFI = "rfi"
    OTHER = "other"


class LinkType(StrEnum):
    """Schedule relationship type between two activities."""

    FS = "FS"
    SS = "SS"
    FF = "FF"
    SF = "SF"


class SourceDocument(_Record):
    """A document that records were read from."""

    doc_id: Annotated[str, Field(min_length=1)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    doc_type: DocType
    file_name: str | None = None
    method: ExtractionMethod = ExtractionMethod.NATIVE_TEXT
    received_at: AwareDatetime | None = None
    """When the document arrived (email date, upload time), for "as of" reasoning."""
    duplicate_of: str | None = None
    """``doc_id`` of an earlier document with the same sha256, when deduplicated."""


class ExtractionIssue(_Record):
    """A value an extractor could not keep, and why."""

    doc_id: Annotated[str, Field(min_length=1)]
    field: Annotated[str, Field(min_length=1)]
    reason: Annotated[str, Field(min_length=1)]
    """For example ``not_grounded``, ``ambiguous``, ``unreadable`` or ``low_confidence``."""
    detail: str | None = None
    page: Annotated[int, Field(ge=1)] | None = None
    evidence: tuple[Evidence, ...] = Field(default=(), exclude_if=lambda evidence: not evidence)
    """Source text that identifies the issue when the extractor could cite it, for example
    the readings behind a reported conflict."""


class PoLine(_Record):
    line_number: Annotated[int, Field(ge=1)]
    description: Grounded[str] | None = None
    quantity: Grounded[str] | None = None
    attributes: dict[str, Grounded[str]] = Field(default_factory=dict[str, Grounded[str]])


class PoRevision(_Record):
    """One revision of a purchase order, as printed on its own document."""

    doc_id: Annotated[str, Field(min_length=1)]
    po_number: Grounded[str]
    revision: Grounded[str]
    revision_date: Grounded[date] | None = None
    executed: Grounded[bool] | None = None
    """Execution evidenced by both parties' signatures or an explicit execution status."""
    buyer_signature: Grounded[bool] | None = None
    supplier_signature: Grounded[bool] | None = None
    status: Grounded[PoStatus] | None = None
    supersedes: Grounded[str] | None = None
    """The revision this one names as superseded, when it says so explicitly."""
    change_summary: Grounded[str] | None = None
    supplier_name: Grounded[str] | None = None
    package_tag: Grounded[str] | None = None
    total_value: Grounded[Decimal] | None = None
    lines: list[PoLine] = Field(default_factory=list[PoLine])
    attributes: dict[str, Grounded[str]] = Field(default_factory=dict[str, Grounded[str]])
    """Release-critical attributes for the package, merged across lines."""

    @property
    def party_signatures(self) -> tuple[Grounded[bool], ...]:
        return tuple(s for s in (self.buyer_signature, self.supplier_signature) if s is not None)

    @property
    def execution(self) -> Grounded[bool] | None:
        """Return the supported execution status, including for saved PO records."""
        executed = self.executed
        if executed is None or not executed.value:
            return executed
        signatures = self.party_signatures
        if any(not s.value for s in signatures):
            return None
        # Older extractions saved a bare signature mark as execution evidence.
        if executed.evidence.quote.lower().startswith("/s/") or any(
            executed.evidence == s.evidence for s in signatures
        ):
            return executed if len(signatures) == 2 else None
        return executed


class SubmittalRevision(_Record):
    """One revision of a shop drawing or product data submittal."""

    doc_id: Annotated[str, Field(min_length=1)]
    submittal_number: Grounded[str]
    revision: Grounded[str]
    revision_date: Grounded[date] | None = None
    title: Grounded[str] | None = None
    spec_section: Grounded[str] | None = None
    package_tag: Grounded[str] | None = None
    sheets: list[str] = Field(default_factory=list[str])
    attributes: dict[str, Grounded[str]] = Field(default_factory=dict[str, Grounded[str]])


class Stamp(_Record):
    """A review stamp. It is only valid for the revision it names (SPEC §4.5)."""

    doc_id: Annotated[str, Field(min_length=1)]
    submittal_number: Grounded[str] | None = None
    applies_to_revision: Grounded[str] | None = None
    disposition: Grounded[Disposition] | None = None
    reviewer_name: Grounded[str] | None = None
    reviewer_role: Grounded[Role] | None = None
    stamp_date: Grounded[date] | None = None
    readability: Readability = Readability.CLEAR
    method: ExtractionMethod = ExtractionMethod.NATIVE_TEXT


class Transmittal(_Record):
    doc_id: Annotated[str, Field(min_length=1)]
    transmittal_number: Grounded[str] | None = None
    transmittal_date: Grounded[date] | None = None
    submittal_number: Grounded[str] | None = None
    revision: Grounded[str] | None = None
    disposition: Grounded[Disposition] | None = None
    """Disposition stated in the transmittal body, when it states one."""
    sender: Grounded[str] | None = None
    recipient: Grounded[str] | None = None

    @property
    def has_evidence(self) -> bool:
        """An empty extraction has no grounded fields beyond its document ID."""
        return any(
            (
                self.transmittal_number,
                self.transmittal_date,
                self.submittal_number,
                self.revision,
                self.disposition,
                self.sender,
                self.recipient,
            )
        )


class ReviewNote(_Record):
    """One numbered review note on a submittal revision.

    ``blocking`` is decided by the project policy, not by a model. ``classification_basis``
    names the policy rule that decided it, so the decision traces back to policy.
    """

    doc_id: Annotated[str, Field(min_length=1)]
    submittal_number: str | None = None
    revision: str | None = None
    note_number: Annotated[str, Field(min_length=1)]
    text: Grounded[str]
    category: str | None = None
    blocking: bool
    classification_basis: Annotated[str, Field(min_length=1)]


class NoteClosure(_Record):
    """A response to one or more review notes: usually one that closes them.

    ``closes`` is ``False`` for a response that says a note stays open ("comment 1 is
    still open"), and ``None`` when the wording does not settle it.
    """

    doc_id: Annotated[str, Field(min_length=1)]
    submittal_number: str | None = None
    revision: str | None = None
    """The submittal revision whose notes this answers, when stated."""
    note_numbers: list[str] = Field(default_factory=list[str])
    closes: bool | None = True
    closed_by: Grounded[str] | None = None
    closer_role: Grounded[Role] | None = None
    closure_date: Grounded[date] | None = None
    closed_at: Grounded[AwareDatetime] | None = None
    """Send time of an email response, when known."""
    full_coverage: bool | None = None
    """True when the closure addresses the whole note; ``None`` when that is unclear."""
    source: ClosureSource = ClosureSource.OTHER
    statement: Grounded[str] | None = None


class AuthorityEntry(_Record):
    """One row of the authority matrix."""

    doc_id: Annotated[str, Field(min_length=1)]
    person_name: Grounded[str]
    role: Grounded[Role]
    package_types: list[PackageType] = Field(default_factory=list[PackageType])
    """Package types the row covers; empty when the matrix does not restrict them."""
    package_types_evidence: Evidence | None = None
    actions: list[AuthorityAction] = Field(default_factory=list[AuthorityAction])
    """Actions the row allows; empty when the matrix does not say (then ``scope`` is read)."""
    actions_evidence: Evidence | None = None
    value_limit: Grounded[Decimal] | None = None
    """``None`` when the matrix states no limit."""
    scope: Grounded[str] | None = None
    effective_date: Grounded[date] | None = None
    end_date: Grounded[date] | None = None
    """Last day the row is in force, inclusive; ``None`` when open-ended."""


class Delegation(_Record):
    """A delegation of approval authority for a date window."""

    doc_id: Annotated[str, Field(min_length=1)]
    from_person: Grounded[str]
    to_person: Grounded[str]
    role: Grounded[Role] | None = None
    start_date: Grounded[date] | None = None
    end_date: Grounded[date] | None = None
    package_types: list[PackageType] = Field(default_factory=list[PackageType])
    package_types_evidence: Evidence | None = None
    actions: list[AuthorityAction] = Field(default_factory=list[AuthorityAction])
    """Actions delegated; empty when the letter does not say (then ``scope`` is read)."""
    actions_evidence: Evidence | None = None
    value_limit: Grounded[Decimal] | None = None
    scope: Grounded[str] | None = None
    reference: Grounded[str] | None = None
    timezone: str | None = None
    """IANA zone the dates are stated in; the project zone when ``None``."""


class ContractClause(_Record):
    doc_id: Annotated[str, Field(min_length=1)]
    kind: Annotated[str, Field(min_length=1)]
    """For example ``shop_drawing_approval``, ``deviations``, ``precedence``,
    ``early_release`` or ``required_approvers``."""
    ref: str | None = None
    text: Grounded[str]


class Addendum(_Record):
    doc_id: Annotated[str, Field(min_length=1)]
    number: Grounded[str]
    issue_date: Grounded[date] | None = None
    affected_package_types: list[PackageType] = Field(default_factory=list[PackageType])
    affected_evidence: Evidence | None = None
    changes: dict[str, Grounded[str]] = Field(default_factory=dict[str, Grounded[str]])
    """New attribute requirements, keyed by catalog attribute key."""
    summary: Grounded[str] | None = None


class ReleaseAuthorization(_Record):
    """A written early or partial release authorization (SPEC §4.10)."""

    doc_id: Annotated[str, Field(min_length=1)]
    package_tag: Grounded[str] | None = None
    signer_name: Grounded[str] | None = None
    signer_role: Grounded[Role] | None = None
    signed_date: Grounded[date] | None = None
    signed_at: Grounded[AwareDatetime] | None = None
    """When the authorization was sent or signed, if a time is known (an email's send
    time). Checked against delegation windows in the delegation's own time zone."""
    scope_text: Grounded[str]
    sections: list[int] | None = None
    """Released section numbers when the scope names them exactly; ``None`` otherwise."""
    valid_from: Grounded[date] | None = None
    valid_until: Grounded[date] | None = None


class CommercialStatus(_Record):
    doc_id: Annotated[str, Field(min_length=1)]
    price_confirmed: Grounded[bool] | None = None
    deposit_paid: Grounded[bool] | None = None


class Quote(_Record):
    """A supplier quote with its lead-time basis (SPEC §4.11).

    ``week_type`` and ``clock_basis`` are ``None`` when the quote does not state them.
    ``ambiguities`` lists wording that could mean more than one basis; a quote with an
    ambiguity is never assigned a basis.
    """

    doc_id: Annotated[str, Field(min_length=1)]
    quote_number: Grounded[str] | None = None
    supplier_name: Grounded[str] | None = None
    quote_date: Grounded[date] | None = None
    package_tag: Grounded[str] | None = None
    lead_time_min_weeks: Grounded[Decimal] | None = None
    lead_time_max_weeks: Grounded[Decimal] | None = None
    week_type: Grounded[WeekType] | None = None
    clock_basis: Grounded[ClockBasis] | None = None
    validity_date: Grounded[date] | None = None
    transit_days: Grounded[int] | None = None
    incoterms: Grounded[str] | None = None
    ambiguities: list[str] = Field(default_factory=list[str])
    supplier_question: str | None = None


class ActivityLink(_Record):
    predecessor: Annotated[str, Field(min_length=1)]
    """Activity code of the predecessor."""
    link_type: LinkType = LinkType.FS
    lag_days: int = 0


class ScheduleActivity(_Record):
    doc_id: Annotated[str, Field(min_length=1)]
    activity_code: Annotated[str, Field(min_length=1)]
    name: Grounded[str]
    package_tag: Grounded[str] | None = None
    duration_days: Annotated[int, Field(ge=0)] | None = None
    start_date: Grounded[date] | None = None
    finish_date: Grounded[date] | None = None
    ros_date: Grounded[date] | None = None
    total_float_days: Grounded[int] | None = None
    critical: bool | None = None
    calendar: str | None = None
    predecessors: list[ActivityLink] = Field(default_factory=list[ActivityLink])


class PackageRecords(_Record):
    """Everything known about one package as of a moment: the input to tools 2 to 8.

    Project-wide records (authority matrix, delegations, contract clauses, addenda,
    schedule) are included in full; tools decide what applies to the package.
    """

    project_id: Annotated[str, Field(min_length=1)]
    package_id: Annotated[str, Field(min_length=1)]
    package_type: PackageType
    owner_furnished: bool = False
    description: str | None = None
    as_of: AwareDatetime
    synthetic_data: bool
    documents: list[SourceDocument] = Field(default_factory=list[SourceDocument])
    po_revisions: list[PoRevision] = Field(default_factory=list[PoRevision])
    submittal_revisions: list[SubmittalRevision] = Field(default_factory=list[SubmittalRevision])
    transmittals: list[Transmittal] = Field(default_factory=list[Transmittal])
    stamps: list[Stamp] = Field(default_factory=list[Stamp])
    review_notes: list[ReviewNote] = Field(default_factory=list[ReviewNote])
    note_closures: list[NoteClosure] = Field(default_factory=list[NoteClosure])
    authority_entries: list[AuthorityEntry] = Field(default_factory=list[AuthorityEntry])
    delegations: list[Delegation] = Field(default_factory=list[Delegation])
    contract_clauses: list[ContractClause] = Field(default_factory=list[ContractClause])
    addenda: list[Addendum] = Field(default_factory=list[Addendum])
    release_authorizations: list[ReleaseAuthorization] = Field(
        default_factory=list[ReleaseAuthorization]
    )
    commercial: CommercialStatus | None = None
    quotes: list[Quote] = Field(default_factory=list[Quote])
    schedule_activities: list[ScheduleActivity] = Field(default_factory=list[ScheduleActivity])
    issues: list[ExtractionIssue] = Field(default_factory=list[ExtractionIssue])

    def document(self, doc_id: str) -> SourceDocument | None:
        return next((d for d in self.documents if d.doc_id == doc_id), None)


__all__ = [
    "ActivityLink",
    "Addendum",
    "AuthorityEntry",
    "ClosureSource",
    "CommercialStatus",
    "ContractClause",
    "Delegation",
    "ExtractionIssue",
    "Grounded",
    "LinkType",
    "NoteClosure",
    "PackageRecords",
    "PoLine",
    "PoRevision",
    "PoStatus",
    "Quote",
    "Readability",
    "ReleaseAuthorization",
    "ReviewNote",
    "ScheduleActivity",
    "SourceDocument",
    "Stamp",
    "SubmittalRevision",
    "Transmittal",
]
