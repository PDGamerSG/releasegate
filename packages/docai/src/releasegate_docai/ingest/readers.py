"""The reader registry: which extractors read which kind of document.

A :class:`Reader` takes a file's bytes and a :class:`ReadContext` (its name, content id,
sha256, classified type and the package type) and returns an :class:`Extracted` bundle:
lists of typed records plus the issues met. The pipeline runs every reader registered for
a document's type, and for an email also every reader registered for
:attr:`~releasegate_core.enums.DocType.EMAIL`, so a delegation email is read both as a
delegation and for note closures.

A type with no registered reader is an **empty slot**: its documents are classified and
listed, and each gets an ``ExtractionIssue`` with reason ``no_reader``, so a missing
reader is never mistaken for a document that says nothing. To fill a slot, wrap the
extractor in a :class:`Reader` and pass a registry with it to
:func:`~releasegate_docai.ingest.ingest_package` (or add it to :data:`DEFAULT_READERS`)::

    QUOTE = Reader("quote", lambda data, c: Extracted(
        quotes=[...], issues=[...]))
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields

from releasegate_core.enums import DocType, ExtractionMethod, PackageType
from releasegate_core.envelope import ModelUsage
from releasegate_core.evidence import Evidence
from releasegate_core.records import (
    Addendum,
    AuthorityEntry,
    ClosureSource,
    CommercialStatus,
    ContractClause,
    Delegation,
    ExtractionIssue,
    NoteClosure,
    PoRevision,
    Quote,
    ReleaseAuthorization,
    ReviewNote,
    ScheduleActivity,
    Stamp,
    SubmittalRevision,
    Transmittal,
)
from releasegate_docai.extract.addendum import read_addendum
from releasegate_docai.extract.authority import read_authority_matrix
from releasegate_docai.extract.closures import read_note_closures
from releasegate_docai.extract.commercial import commercial_from_po
from releasegate_docai.extract.contract_release import read_release_withholding
from releasegate_docai.extract.delegation import read_delegation
from releasegate_docai.extract.deposit import DepositConfirmation, read_deposit
from releasegate_docai.extract.early_release import read_early_release
from releasegate_docai.extract.fallback import ExtractionFallback
from releasegate_docai.extract.labels import Line
from releasegate_docai.extract.po import read_purchase_order
from releasegate_docai.extract.quote import read_quote
from releasegate_docai.extract.review_notes import read_review_comments
from releasegate_docai.extract.schedule import read_schedule
from releasegate_docai.extract.stamp import extract_stamp, has_stamp, recover_stamp
from releasegate_docai.extract.submittal import read_submittal
from releasegate_docai.extract.transmittal import read_transmittal
from releasegate_docai.extract.written_approval import read_written_approval
from releasegate_docai.pages import read_pdf


@dataclass(frozen=True, slots=True)
class ReadContext:
    """What a reader knows about the file besides its bytes."""

    file_name: str
    doc_id: str
    sha256: str
    doc_type: DocType
    package_type: PackageType | None = None
    """The package type when the caller or the package tag gave it; ``None`` lets a
    reader choose the attribute catalog from the document."""
    fallback: ExtractionFallback | None = None


@dataclass(slots=True)
class Extracted:
    """Records read from one document. Every list is optional."""

    po_revisions: list[PoRevision] = field(default_factory=list[PoRevision])
    submittal_revisions: list[SubmittalRevision] = field(default_factory=list[SubmittalRevision])
    transmittals: list[Transmittal] = field(default_factory=list[Transmittal])
    stamps: list[Stamp] = field(default_factory=list[Stamp])
    review_notes: list[ReviewNote] = field(default_factory=list[ReviewNote])
    note_closures: list[NoteClosure] = field(default_factory=list[NoteClosure])
    authority_entries: list[AuthorityEntry] = field(default_factory=list[AuthorityEntry])
    delegations: list[Delegation] = field(default_factory=list[Delegation])
    contract_clauses: list[ContractClause] = field(default_factory=list[ContractClause])
    addenda: list[Addendum] = field(default_factory=list[Addendum])
    release_authorizations: list[ReleaseAuthorization] = field(
        default_factory=list[ReleaseAuthorization]
    )
    commercial: list[CommercialStatus] = field(default_factory=list[CommercialStatus])
    quotes: list[Quote] = field(default_factory=list[Quote])
    schedule_activities: list[ScheduleActivity] = field(default_factory=list[ScheduleActivity])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    deposits: list[DepositConfirmation] = field(default_factory=list[DepositConfirmation])
    """Deposit confirmations with the order each names. Ingestion keeps, as commercial
    status, only those whose order is one of the package's own."""
    package_types: list[PackageType] = field(default_factory=list[PackageType])
    """Package types the document's attribute tables matched, when no package type was
    given. Used only to infer the package type; never a record."""
    model_usage: list[ModelUsage] = field(default_factory=list[ModelUsage])

    def extend(self, other: Extracted) -> None:
        for item in fields(self):
            getattr(self, item.name).extend(getattr(other, item.name))

    def counts(self) -> dict[str, int]:
        """Records per kind, for the kinds this bundle holds."""
        skip = {"issues", "package_types", "model_usage"}
        return {
            item.name: len(getattr(self, item.name))
            for item in fields(self)
            if item.name not in skip and getattr(self, item.name)
        }


@dataclass(frozen=True, slots=True)
class Reader:
    """A named extractor: ``read(data, context)`` gives the records of one document."""

    name: str
    read: Callable[[bytes, ReadContext], Extracted]


ReaderRegistry = Mapping[DocType, tuple[Reader, ...]]


# --- Readers for the extractors that exist ---------------------------------------------


def _unrecorded(data: bytes, context: ReadContext) -> ExtractionIssue:
    """Cite the first-page heading when no records could represent the document."""
    page = next(iter(read_pdf(data)), None)
    words = next(iter(page.lines()), None) if page is not None else None
    evidence: tuple[Evidence, ...] = ()
    if page is not None and words:
        heading = Line(page.number, tuple(words)).located
        evidence = (
            Evidence(
                doc_id=context.doc_id,
                sha256=context.sha256,
                page=heading.page,
                bbox=heading.bbox,
                quote=heading.text,
                method=ExtractionMethod.OCR
                if page.source == "ocr"
                else ExtractionMethod.NATIVE_TEXT,
            ),
        )
    return ExtractionIssue(
        doc_id=context.doc_id,
        field="document",
        reason="no_usable_records",
        page=evidence[0].page if evidence else None,
        evidence=evidence,
    )


def _purchase_order(data: bytes, context: ReadContext) -> Extracted:
    result = read_purchase_order(
        data,
        doc_id=context.doc_id,
        sha256=context.sha256,
        package_type=context.package_type,
        fallback=context.fallback,
    )
    record = result.record
    if record is None:
        result.issues.append(_unrecorded(data, context))
    commercial = commercial_from_po(record) if record is not None else None
    return Extracted(
        po_revisions=[record] if record is not None else [],
        commercial=[commercial] if commercial is not None else [],
        issues=result.issues,
        package_types=[result.package_type]
        if context.package_type is None and result.package_type is not None
        else [],
    )


def _submittal(data: bytes, context: ReadContext) -> Extracted:
    result = read_submittal(
        data,
        doc_id=context.doc_id,
        sha256=context.sha256,
        package_type=context.package_type,
        fallback=context.fallback,
    )
    if result.record is None:
        result.issues.append(_unrecorded(data, context))
    return Extracted(
        submittal_revisions=[result.record] if result.record is not None else [],
        issues=result.issues,
        package_types=[result.package_type]
        if context.package_type is None and result.package_type is not None
        else [],
    )


def _stamp(data: bytes, context: ReadContext) -> Extracted:
    pages = read_pdf(data)
    result = (
        extract_stamp(pages, doc_id=context.doc_id, sha256=context.sha256)
        if has_stamp(pages)
        else None
    )
    if context.fallback is not None:
        result = recover_stamp(
            result, pages, doc_id=context.doc_id, sha256=context.sha256, fallback=context.fallback
        )
    return Extracted(stamps=[result.record], issues=result.issues) if result else Extracted()


def _transmittal(data: bytes, context: ReadContext) -> Extracted:
    result = read_transmittal(
        data, doc_id=context.doc_id, sha256=context.sha256, fallback=context.fallback
    )
    record = result.record
    if record is None or not record.has_evidence:
        return Extracted(issues=[*result.issues, _unrecorded(data, context)])
    return Extracted(transmittals=[record], issues=result.issues)


def _review_comments(data: bytes, context: ReadContext) -> Extracted:
    result = read_review_comments(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    return Extracted(review_notes=result.notes, issues=result.issues)


def _note_closures(data: bytes, context: ReadContext) -> Extracted:
    source = ClosureSource.RFI if context.doc_type is DocType.RFI else ClosureSource.OTHER
    result = read_note_closures(
        data,
        doc_id=context.doc_id,
        sha256=context.sha256,
        file_name=context.file_name,
        source=source,
    )
    return Extracted(note_closures=result.closures, issues=result.issues)


def _quote(data: bytes, context: ReadContext) -> Extracted:
    result = read_quote(
        data,
        doc_id=context.doc_id,
        sha256=context.sha256,
        file_name=context.file_name,
        fallback=context.fallback,
    )
    return Extracted(
        quotes=[result.quote] if result.quote is not None else [], issues=result.issues
    )


def _authority_matrix(data: bytes, context: ReadContext) -> Extracted:
    result = read_authority_matrix(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    return Extracted(authority_entries=result.entries, issues=result.issues)


def _delegation(data: bytes, context: ReadContext) -> Extracted:
    result = read_delegation(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    if context.doc_type is not DocType.DELEGATION and not result.delegations:
        # An ordinary email: that it delegates nothing is not an issue.
        return Extracted()
    return Extracted(delegations=result.delegations, issues=result.issues)


def _early_release(data: bytes, context: ReadContext) -> Extracted:
    result = read_early_release(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    if context.doc_type is not DocType.EARLY_RELEASE and not result.authorizations:
        # An ordinary email: that it releases nothing is not an issue.
        return Extracted()
    return Extracted(release_authorizations=result.authorizations, issues=result.issues)


def _addendum(data: bytes, context: ReadContext) -> Extracted:
    result = read_addendum(data, doc_id=context.doc_id, sha256=context.sha256)
    found = [result.addendum] if result.addendum is not None else []
    return Extracted(addenda=found, issues=result.issues)


def _contract_release(data: bytes, context: ReadContext) -> Extracted:
    if context.file_name.lower().endswith((".eml", ".msg")):
        # Email notices are read with their thread and the package's order numbers.
        return Extracted()
    return Extracted(
        issues=read_release_withholding(
            data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
        )
    )


def _deposit(data: bytes, context: ReadContext) -> Extracted:
    result = read_deposit(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    if not result.confirmations:
        # An ordinary email: that it confirms no deposit is not an issue.
        return Extracted()
    return Extracted(deposits=result.confirmations, issues=result.issues)


def _written_approval(data: bytes, context: ReadContext) -> Extracted:
    result = read_written_approval(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    if not result.approvals:
        # An ordinary email: that it approves nothing is not an issue.
        return Extracted()
    return Extracted(stamps=result.approvals, issues=result.issues)


def _schedule(data: bytes, context: ReadContext) -> Extracted:
    result = read_schedule(
        data, doc_id=context.doc_id, sha256=context.sha256, file_name=context.file_name
    )
    return Extracted(schedule_activities=result.activities, issues=result.issues)


PURCHASE_ORDER = Reader("purchase_order", _purchase_order)
"""Adds the price confirmation of an executed order that prints its total."""
SUBMITTAL = Reader("submittal", _submittal)
STAMP = Reader("stamp", _stamp)
"""Adds a stamp record only when the document prints a review stamp heading."""
TRANSMITTAL = Reader("transmittal", _transmittal)
REVIEW_COMMENTS = Reader("review_comments", _review_comments)
NOTE_CLOSURES = Reader("note_closures", _note_closures)
QUOTE = Reader("quote", _quote)
AUTHORITY_MATRIX = Reader("authority_matrix", _authority_matrix)
DELEGATION = Reader("delegation", _delegation)
"""Registered for delegations and for every email; an email that delegates nothing gives
nothing, not an issue."""
EARLY_RELEASE = Reader("early_release", _early_release)
"""Registered for release authorizations and for every email; an email that releases
nothing gives nothing, not an issue."""
SCHEDULE = Reader("schedule", _schedule)
DEPOSIT = Reader("deposit", _deposit)
WRITTEN_APPROVAL = Reader("written_approval", _written_approval)
"""Registered for every email; an approval it states becomes a stamp record with
``method = email``. An email that approves nothing gives nothing."""
"""Registered for every email; an email that confirms no deposit gives nothing."""
ADDENDUM = Reader("addendum", _addendum)
"""Adds an addendum record only when the document prints an addendum number."""
CONTRACT_RELEASE = Reader("contract_release", _contract_release)
"""Cites explicit release withholding in contracts and contract letters."""


DEFAULT_READERS: dict[DocType, tuple[Reader, ...]] = {
    DocType.PURCHASE_ORDER: (PURCHASE_ORDER,),
    DocType.SUBMITTAL: (SUBMITTAL, STAMP),
    DocType.TRANSMITTAL: (TRANSMITTAL, STAMP),
    DocType.REVIEW_COMMENTS: (REVIEW_COMMENTS,),
    DocType.EMAIL: (NOTE_CLOSURES, DELEGATION, EARLY_RELEASE, DEPOSIT, WRITTEN_APPROVAL),
    DocType.RFI: (NOTE_CLOSURES,),
    DocType.QUOTE: (QUOTE,),
    DocType.AUTHORITY_MATRIX: (AUTHORITY_MATRIX,),
    DocType.DELEGATION: (DELEGATION,),
    DocType.SCHEDULE: (SCHEDULE,),
    DocType.EARLY_RELEASE: (EARLY_RELEASE,),
    DocType.ADDENDUM: (ADDENDUM,),
    DocType.CONTRACT: (CONTRACT_RELEASE,),
    # Empty slot: classified and listed, each document reported as ``no_reader``.
    DocType.PD_LOG: (),  # procurement and delivery log rows
}
"""The registry :func:`~releasegate_docai.ingest.ingest_package` uses by default.

Unknown documents are never read. A type missing from a registry is treated as an empty
slot."""


def with_readers(
    base: ReaderRegistry, **added: tuple[Reader, ...]
) -> dict[DocType, tuple[Reader, ...]]:
    """``base`` with the readers of some types replaced: ``with_readers(DEFAULT_READERS,
    quote=(QUOTE,))``."""
    registry = dict(base)
    for name, readers in added.items():
        registry[DocType(name)] = readers
    return registry


__all__ = [
    "ADDENDUM",
    "DEFAULT_READERS",
    "DEPOSIT",
    "NOTE_CLOSURES",
    "PURCHASE_ORDER",
    "REVIEW_COMMENTS",
    "STAMP",
    "SUBMITTAL",
    "TRANSMITTAL",
    "WRITTEN_APPROVAL",
    "Extracted",
    "ReadContext",
    "Reader",
    "ReaderRegistry",
    "with_readers",
]
