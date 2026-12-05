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

from releasegate_core.enums import DocType, PackageType
from releasegate_core.envelope import ModelUsage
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
from releasegate_docai.extract.closures import read_note_closures
from releasegate_docai.extract.po import read_purchase_order
from releasegate_docai.extract.review_notes import read_review_comments
from releasegate_docai.extract.stamp import extract_stamp, has_stamp
from releasegate_docai.extract.submittal import read_submittal
from releasegate_docai.extract.transmittal import read_transmittal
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


def _purchase_order(data: bytes, context: ReadContext) -> Extracted:
    result = read_purchase_order(
        data, doc_id=context.doc_id, sha256=context.sha256, package_type=context.package_type
    )
    return Extracted(
        po_revisions=[result.record] if result.record is not None else [],
        issues=result.issues,
        package_types=[result.package_type]
        if context.package_type is None and result.package_type is not None
        else [],
    )


def _submittal(data: bytes, context: ReadContext) -> Extracted:
    result = read_submittal(
        data, doc_id=context.doc_id, sha256=context.sha256, package_type=context.package_type
    )
    return Extracted(
        submittal_revisions=[result.record] if result.record is not None else [],
        issues=result.issues,
        package_types=[result.package_type]
        if context.package_type is None and result.package_type is not None
        else [],
    )


def _stamp(data: bytes, context: ReadContext) -> Extracted:
    pages = read_pdf(data)
    if not has_stamp(pages):
        return Extracted()
    result = extract_stamp(pages, doc_id=context.doc_id, sha256=context.sha256)
    return Extracted(stamps=[result.record], issues=result.issues)


def _transmittal(data: bytes, context: ReadContext) -> Extracted:
    result = read_transmittal(data, doc_id=context.doc_id, sha256=context.sha256)
    return Extracted(
        transmittals=[result.record] if result.record is not None else [], issues=result.issues
    )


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


PURCHASE_ORDER = Reader("purchase_order", _purchase_order)
SUBMITTAL = Reader("submittal", _submittal)
STAMP = Reader("stamp", _stamp)
"""Adds a stamp record only when the document prints a review stamp heading."""
TRANSMITTAL = Reader("transmittal", _transmittal)
REVIEW_COMMENTS = Reader("review_comments", _review_comments)
NOTE_CLOSURES = Reader("note_closures", _note_closures)


DEFAULT_READERS: dict[DocType, tuple[Reader, ...]] = {
    DocType.PURCHASE_ORDER: (PURCHASE_ORDER,),
    DocType.SUBMITTAL: (SUBMITTAL, STAMP),
    DocType.TRANSMITTAL: (TRANSMITTAL, STAMP),
    DocType.REVIEW_COMMENTS: (REVIEW_COMMENTS,),
    DocType.EMAIL: (NOTE_CLOSURES,),
    DocType.RFI: (NOTE_CLOSURES,),
    # Empty slots: classified and listed, each document reported as ``no_reader``.
    DocType.QUOTE: (),  # quotes: lead time, clock basis, validity, transit, Incoterms
    DocType.AUTHORITY_MATRIX: (),  # authority entries
    DocType.DELEGATION: (),  # delegations (letters and emails)
    DocType.CONTRACT: (),  # contract clauses
    DocType.ADDENDUM: (),  # addenda
    DocType.SCHEDULE: (),  # schedule activities from P6 XER or MS Project XML
    DocType.PD_LOG: (),  # procurement and delivery log rows
    DocType.EARLY_RELEASE: (),  # early or partial release authorizations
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
    "DEFAULT_READERS",
    "NOTE_CLOSURES",
    "PURCHASE_ORDER",
    "REVIEW_COMMENTS",
    "STAMP",
    "SUBMITTAL",
    "TRANSMITTAL",
    "Extracted",
    "ReadContext",
    "Reader",
    "ReaderRegistry",
    "with_readers",
]
