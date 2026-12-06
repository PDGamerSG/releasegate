"""Enumerations shared by every ReleaseGate component.

Values are the exact strings used in the ``releasegate/1.0`` envelope (SPEC §5-§8),
so they are part of the public contract. Changing a value needs a schema version bump.
"""

from __future__ import annotations

import re
from enum import StrEnum


class DecisionStatus(StrEnum):
    """Release decision for one package (SPEC §6).

    Ordered from most to least severe in :data:`DECISION_SEVERITY`. ``ready`` is only
    ever produced when every rule passes with evidence; nothing defaults to it.
    """

    BLOCKED = "blocked"
    """At least one rule fails on authoritative evidence."""
    NEEDS_HUMAN = "needs_human"
    """No rule fails, but at least one is unresolved and a named role must act."""
    READY_PARTIAL = "ready_partial"
    """Every rule passes only through a valid early or partial release exception (R9)."""
    READY = "ready"
    """Every rule passes with evidence. The package may be released in full."""


DECISION_SEVERITY: dict[DecisionStatus, int] = {
    DecisionStatus.BLOCKED: 0,
    DecisionStatus.NEEDS_HUMAN: 1,
    DecisionStatus.READY_PARTIAL: 2,
    DecisionStatus.READY: 3,
}
"""Lower is more severe. Used for aggregation and priority ranking."""


class RuleStatus(StrEnum):
    """Outcome of one release rule or one checker finding."""

    PASS = "pass"
    """Satisfied, with evidence."""
    FAIL = "fail"
    """Violated, with evidence."""
    UNRESOLVED = "unresolved"
    """Evidence is missing, ambiguous or unreadable. Never treated as a pass."""


class EnvelopeStatus(StrEnum):
    """Top-level ``status`` of a ``releasegate/1.0`` envelope.

    ``check_release_readiness`` uses the four decision values. Other specialists use
    ``ok`` when they produced a complete answer, ``needs_human`` when they abstained,
    and ``error`` when the input could not be processed.
    """

    READY = "ready"
    READY_PARTIAL = "ready_partial"
    BLOCKED = "blocked"
    NEEDS_HUMAN = "needs_human"
    OK = "ok"
    ERROR = "error"

    @classmethod
    def from_decision(cls, decision: DecisionStatus) -> EnvelopeStatus:
        return cls(decision.value)


class DocType(StrEnum):
    """Kind of project document, as decided by the classifier."""

    PURCHASE_ORDER = "purchase_order"
    SUBMITTAL = "submittal"
    """Shop drawings or product data, with attribute tables and a revision."""
    TRANSMITTAL = "transmittal"
    """Cover sheet returning a review result, usually carrying the review stamp."""
    REVIEW_COMMENTS = "review_comments"
    """Numbered review notes issued with an approved-as-noted disposition."""
    EMAIL = "email"
    AUTHORITY_MATRIX = "authority_matrix"
    DELEGATION = "delegation"
    CONTRACT = "contract"
    ADDENDUM = "addendum"
    QUOTE = "quote"
    SCHEDULE = "schedule"
    """P6 XER or MS Project XML."""
    PD_LOG = "pd_log"
    """Procurement and delivery log spreadsheet."""
    RFI = "rfi"
    EARLY_RELEASE = "early_release"
    """Written early or partial release authorization."""
    UNKNOWN = "unknown"
    """Classifier confidence was too low. Never forced into a type."""


class Disposition(StrEnum):
    """Reviewer disposition on a submittal review stamp (SPEC §4.5).

    A stamp is only valid for the revision it names.
    """

    APPROVED = "approved"
    """No exceptions taken, or approved."""
    APPROVED_AS_NOTED = "approved_as_noted"
    """Approved as noted, or make corrections noted. Notes may block release."""
    REVISE_AND_RESUBMIT = "revise_and_resubmit"
    REJECTED = "rejected"
    FOR_RECORD_ONLY = "for_record_only"
    """Reviewed for general conformance, or for record only. Permits release only if
    the project policy says so."""

    @classmethod
    def parse(cls, text: str) -> Disposition | None:
        """Map stamp legend wording to a disposition, or ``None`` if it is not one.

        Longer phrases are matched first, so "approved as noted" never reads as
        "approved". Unknown wording returns ``None``; it is never guessed.
        """
        normalized = _normalize_words(text)
        if not normalized:
            return None
        for phrase, disposition in _DISPOSITION_PHRASES:
            if normalized == phrase:
                return disposition
        return None


def _normalize_words(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+", text.lower()))


_DISPOSITION_PHRASES: list[tuple[str, Disposition]] = sorted(
    [
        ("no exceptions taken", Disposition.APPROVED),
        ("no exception taken", Disposition.APPROVED),
        ("reviewed no exceptions taken", Disposition.APPROVED),
        ("approved", Disposition.APPROVED),
        ("approved as submitted", Disposition.APPROVED),
        ("approved as noted", Disposition.APPROVED_AS_NOTED),
        ("approved as corrected", Disposition.APPROVED_AS_NOTED),
        ("make corrections noted", Disposition.APPROVED_AS_NOTED),
        ("furnish as corrected", Disposition.APPROVED_AS_NOTED),
        ("exceptions noted", Disposition.APPROVED_AS_NOTED),
        ("revise and resubmit", Disposition.REVISE_AND_RESUBMIT),
        ("revise resubmit", Disposition.REVISE_AND_RESUBMIT),
        ("amend and resubmit", Disposition.REVISE_AND_RESUBMIT),
        ("rejected", Disposition.REJECTED),
        ("not approved", Disposition.REJECTED),
        ("for record only", Disposition.FOR_RECORD_ONLY),
        ("for information only", Disposition.FOR_RECORD_ONLY),
        ("reviewed for general conformance", Disposition.FOR_RECORD_ONLY),
        ("receipt acknowledged", Disposition.FOR_RECORD_ONLY),
    ],
    key=lambda item: -len(item[0]),
)


class Role(StrEnum):
    """Project role that owns an action or an approval. Used in hand-offs."""

    BUYER = "buyer"
    PROCUREMENT_MANAGER = "procurement_manager"
    PROJECT_ENGINEER = "project_engineer"
    ENGINEER_OF_RECORD = "engineer_of_record"
    PROJECT_MANAGER = "project_manager"
    OWNER_REPRESENTATIVE = "owner_representative"
    SUPPLIER = "supplier"
    CONTRACTS_MANAGER = "contracts_manager"
    DOCUMENT_CONTROLLER = "document_controller"
    SCHEDULER = "scheduler"


class AuthorityAction(StrEnum):
    """What an authority matrix row or a delegation lets a person do (SPEC §4.7)."""

    APPROVE_SUBMITTAL = "approve_submittal"
    """Approve shop drawings and submittals."""
    RELEASE_TO_MANUFACTURE = "release_to_manufacture"
    EARLY_RELEASE = "early_release"
    """Authorize an early or partial release."""
    APPROVE_CHANGE_ORDER = "approve_change_order"
    """Approve purchase order changes."""


class UserRole(StrEnum):
    """Access role of a user inside an organization (SPEC §17)."""

    ADMIN = "admin"
    BUYER = "buyer"
    ENGINEER = "engineer"
    PM = "pm"
    OWNER_REP = "owner_rep"
    VIEWER = "viewer"


class PackageType(StrEnum):
    """Equipment package type. Each type has its own attribute catalog."""

    SWITCHGEAR = "switchgear"
    SWITCHBOARD = "switchboard"
    TRANSFORMER = "transformer"
    GENERATOR = "generator"
    UPS = "ups"
    PDU = "pdu"
    ATS = "ats"
    OTHER = "other"
    """No catalog applies, so configuration matching is unresolved."""


class ClockBasis(StrEnum):
    """Event that starts a supplier's lead-time clock (SPEC §7.1)."""

    ARO = "aro"
    """After receipt of order."""
    FROM_DRAWING_APPROVAL = "from_drawing_approval"
    FROM_RELEASE = "from_release"
    """From release to manufacture."""
    UNSTATED = "unstated"
    """The quote does not say, or says it ambiguously. Leads to ``needs_human``."""


class WeekType(StrEnum):
    """Whether a lead time in weeks counts calendar weeks or working weeks."""

    CALENDAR = "calendar"
    WORKING = "working"
    UNSTATED = "unstated"


class ExtractionMethod(StrEnum):
    """How a value was read from its source. Drives confidence (SPEC §6)."""

    NATIVE_TEXT = "native_text"
    OCR = "ocr"
    VISION = "vision"
    MODEL_EXTRACTED = "model_extracted"
    SPREADSHEET = "spreadsheet"
    EMAIL = "email"
    SCHEDULE = "schedule"
    STRUCTURED_INPUT = "structured_input"
    """Supplied as a typed record by a caller, for example over MCP."""
    MANUAL = "manual"
    """Entered by a person, for example when resolving a review-queue item."""


class EvidenceKind(StrEnum):
    """What a piece of evidence points at."""

    DOCUMENT = "document"
    """A page region, sheet row or email body in a stored document."""
    ASSUMPTION = "assumption"
    """A policy default used because the documents are silent. Always labeled."""
    POLICY = "policy"
    """A clause of the project policy file."""
    INPUT = "input"
    """A value supplied directly by the caller."""


class ToolName(StrEnum):
    """The ten specialists (SPEC §5)."""

    INGEST_DOCUMENTS = "ingest_documents"
    RESOLVE_CONTROLLING_RECORDS = "resolve_controlling_records"
    MATCH_CONFIGURATION = "match_configuration"
    CHECK_AUTHORITY = "check_authority"
    TRACK_REVIEW_NOTES = "track_review_notes"
    CHECK_RELEASE_READINESS = "check_release_readiness"
    COMPUTE_RELEASE_WINDOW = "compute_release_window"
    RANK_RELEASE_PRIORITY = "rank_release_priority"
    DRAFT_ACTIONS = "draft_actions"
    WATCH_CHANGES = "watch_changes"


class DraftKind(StrEnum):
    """Kinds of document ``draft_actions`` writes (SPEC §5, tool 9). Drafts are never sent."""

    RELEASE_LETTER = "release_letter"
    """Release to manufacture, addressed to the supplier. Only from a ready verdict."""
    RESUBMITTAL_REQUEST = "resubmittal_request"
    """Asks the supplier to resubmit, listing each failing submittal check."""
    APPROVAL_REQUEST = "approval_request"
    """Asks an approving role, usually the engineer of record, for an approval."""
    RFI = "rfi"
    """Request for information: the evidence or answer a hand-off needs."""


class RuleId(StrEnum):
    """Release decision rules (SPEC §6)."""

    R1 = "R1"
    """Controlling PO revision identified and executed."""
    R2 = "R2"
    """Controlling submittal revision identified."""
    R3 = "R3"
    """Disposition permits fabrication."""
    R4 = "R4"
    """Approved-as-noted notes closed."""
    R5 = "R5"
    """Configuration match."""
    R6 = "R6"
    """Approver authority."""
    R7 = "R7"
    """No later addenda or spec changes affecting the package."""
    R8 = "R8"
    """Commercial prerequisites (policy-optional)."""
    R9 = "R9"
    """Early or partial release exception."""
    R10 = "R10"
    """Evidence completeness."""
