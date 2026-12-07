"""The ingestion pipeline (SPEC §5, tool 1): files in, one package's typed records out.

For every file, in order:

1. **Hash.** The sha256 gives the content id (``doc_...``). A file whose bytes were
   already seen is listed with ``duplicate_of`` and read no further, so a document
   uploaded twice under two names never yields two records (SPEC §18, case 12).
2. **Classify.** :class:`~releasegate_docai.classify.Classifier`, rules only unless a
   model client is passed. An ``unknown`` document is listed, reported and never read;
   it is never forced into a type.
3. **Route.** The readers registered for the type run (:mod:`.readers`); an email also
   runs every email reader. Attachments of an email are queued as files of their own.
4. **Extract and ground.** Each reader keeps only values the document prints; dropped
   values come back as issues. In live mode or with a matching replay cassette, a
   model can locate missing values in the text of a classified PDF.
5. **Assemble** one :class:`~releasegate_core.records.PackageRecords`.

**Package type.** Taken from the caller when given. Otherwise from the package tag when
one of its words names exactly one type (``SWGR``, ``SWBD``, ``XFMR``, ``GEN``, ``UPS``,
``PDU``, ``ATS`` or the type's own name). Otherwise from the attribute catalogs the
purchase orders and submittals matched, when they all match the same one. When none of
these settles it, :class:`PackageTypeError` is raised: the type picks the attribute
catalog, so a guess would compare the wrong attributes.

**Package binding.** A purchase order or submittal with a grounded tag for a different
package is left out. Documents with no readable tag stay in the supplied package's
records so they can contribute evidence about its revisions.

Nothing here logs document contents.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import PurePath
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.enums import (
    DocType,
    EnvelopeStatus,
    ExtractionMethod,
    PackageType,
    Role,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope, ModelUsage
from releasegate_core.evidence import Finding, Handoff
from releasegate_core.ids import IdPrefix, content_id, new_id
from releasegate_core.records import (
    CommercialStatus,
    ExtractionIssue,
    Grounded,
    PackageRecords,
    PoRevision,
    ScheduleActivity,
    SourceDocument,
    Stamp,
    SubmittalRevision,
)
from releasegate_docai.classify import Classification, Classifier
from releasegate_docai.extract.contract_release import read_email_release_notices
from releasegate_docai.extract.deposit import DepositConfirmation
from releasegate_docai.extract.fallback import ExtractionFallback
from releasegate_docai.ingest.readers import (
    DEFAULT_READERS,
    Extracted,
    ReadContext,
    Reader,
    ReaderRegistry,
)
from releasegate_docai.llm.client import ModelClient
from releasegate_docai.mail import MailError, MailMessage, parse_mail

log = logging.getLogger(__name__)

MAX_FILES = 500
"""Files read in one run, attachments included; the rest are reported, not read."""

TAG_WORDS: dict[str, PackageType] = {
    "SWGR": PackageType.SWITCHGEAR,
    "SWITCHGEAR": PackageType.SWITCHGEAR,
    "SWBD": PackageType.SWITCHBOARD,
    "SWITCHBOARD": PackageType.SWITCHBOARD,
    "XFMR": PackageType.TRANSFORMER,
    "TRANSFORMER": PackageType.TRANSFORMER,
    "GEN": PackageType.GENERATOR,
    "GENERATOR": PackageType.GENERATOR,
    "UPS": PackageType.UPS,
    "PDU": PackageType.PDU,
    "ATS": PackageType.ATS,
}
"""Package tag words that name a package type, by industry convention."""

_EMAIL_SUFFIXES = frozenset({".eml", ".msg"})
_SCHEDULE_ROS_FIELD = "schedule.ros_date"
_METHODS: dict[str, ExtractionMethod] = {
    ".eml": ExtractionMethod.EMAIL,
    ".msg": ExtractionMethod.EMAIL,
    ".xlsx": ExtractionMethod.SPREADSHEET,
    ".xlsm": ExtractionMethod.SPREADSHEET,
    ".csv": ExtractionMethod.SPREADSHEET,
    ".tsv": ExtractionMethod.SPREADSHEET,
    ".xer": ExtractionMethod.SCHEDULE,
    ".xml": ExtractionMethod.SCHEDULE,
}


class PackageTypeError(ValueError):
    """The package type was not given and could not be read from the tag or documents."""


@dataclass(frozen=True, slots=True)
class InputFile:
    """One uploaded file: its name (with extension) and its bytes."""

    name: str
    data: bytes = field(repr=False)
    parent_doc_id: str | None = None
    """The email this file was attached to, for an attachment."""


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FileReport(_Out):
    """What happened to one file."""

    file_name: str
    doc_id: str
    sha256: str
    size_bytes: Annotated[int, Field(ge=0)]
    doc_type: DocType
    confidence: Annotated[float, Field(ge=0, le=1)]
    classified_by: str
    """``format``, ``cues``, ``model`` or ``none`` (see the classifier)."""
    classification_evidence: str | None = None
    """The words that identified the type."""
    duplicate_of: str | None = None
    parent_doc_id: str | None = None
    readers: list[str] = Field(default_factory=list[str])
    records: dict[str, int] = Field(default_factory=dict[str, int])


class UnknownDocument(_Out):
    """A file the classifier could not type. It is listed and not read."""

    file_name: str
    doc_id: str
    sha256: str
    reason: str
    confidence: Annotated[float, Field(ge=0, le=1)] = 0.0


class IngestResult(_Out):
    """The package's records and an account of every file."""

    records: PackageRecords
    documents: list[SourceDocument]
    """One per file, duplicates included (with ``duplicate_of``)."""
    files: list[FileReport]
    issues: list[ExtractionIssue]
    unknown: list[UnknownDocument]
    package_type_basis: str
    """How the package type was decided."""
    model_usage: list[ModelUsage] = Field(default_factory=list[ModelUsage])


class IngestedDocuments(_Out):
    """``ingest_documents``: the ``releasegate/1.0`` envelope and the records."""

    envelope: Envelope
    result: IngestResult


# --- Package type --------------------------------------------------------------------


def package_type_from_tag(tag: str) -> PackageType | None:
    """The type a package tag names (``SWGR-A`` is switchgear), or ``None``."""
    words = re.findall(r"[A-Z]+", tag.upper())
    types = {TAG_WORDS[word] for word in words if word in TAG_WORDS}
    return types.pop() if len(types) == 1 else None


def _tag_key(tag: str) -> str:
    return re.sub(r"[\s\-\u2013]", "", tag.upper())


def _same_package(printed: str, package_id: str) -> bool:
    key = _tag_key(printed)
    return bool(key) and key == _tag_key(package_id)


# --- Reading one file ----------------------------------------------------------------


def _suffix(name: str) -> str:
    return PurePath(name).suffix.casefold()


def _issue(doc_id: str, name: str, reason: str, detail: str | None = None) -> ExtractionIssue:
    return ExtractionIssue(doc_id=doc_id, field=name, reason=reason, detail=detail)


def _readers_for(doc_type: DocType, is_email: bool, registry: ReaderRegistry) -> list[Reader]:
    chosen: list[Reader] = []
    if is_email and doc_type is not DocType.EMAIL:
        chosen.extend(registry.get(DocType.EMAIL, ()))
    chosen.extend(registry.get(doc_type, ()))
    unique: dict[str, Reader] = {}
    for reader in chosen:
        unique.setdefault(reader.name, reader)
    return list(unique.values())


def _classify(classifier: Classifier, name: str, data: bytes) -> Classification:
    try:
        return classifier.classify(name, data)
    except Exception as error:  # a corrupt workbook or PDF is unknown, not a crash
        log.warning("classification failed for a file: %s", type(error).__name__)
        return Classification(
            doc_type=DocType.UNKNOWN,
            confidence=0.0,
            method="none",
            reason=f"the file could not be read ({type(error).__name__})",
        )


@dataclass(slots=True)
class _Run:
    package_id: str
    registry: ReaderRegistry
    classifier: Classifier
    package_type: PackageType | None
    queue: list[InputFile]
    fallback: ExtractionFallback | None = None
    seen: dict[str, tuple[str, DocType]] = field(default_factory=dict[str, tuple[str, DocType]])
    documents: list[SourceDocument] = field(default_factory=list[SourceDocument])
    files: list[FileReport] = field(default_factory=list[FileReport])
    unknown: list[UnknownDocument] = field(default_factory=list[UnknownDocument])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])
    messages: list[MailMessage] = field(default_factory=list[MailMessage])
    extracted: Extracted = field(default_factory=Extracted)
    usage: list[ModelUsage] = field(default_factory=list[ModelUsage])

    def read(self, item: InputFile) -> None:
        sha256 = hashlib.sha256(item.data).hexdigest()
        doc_id = content_id(sha256)
        if sha256 in self.seen:
            original, doc_type = self.seen[sha256]
            self.documents.append(
                SourceDocument(
                    doc_id=doc_id,
                    sha256=sha256,
                    doc_type=doc_type,
                    file_name=item.name,
                    method=_METHODS.get(_suffix(item.name), ExtractionMethod.NATIVE_TEXT),
                    duplicate_of=original,
                )
            )
            self.files.append(
                FileReport(
                    file_name=item.name,
                    doc_id=doc_id,
                    sha256=sha256,
                    size_bytes=len(item.data),
                    doc_type=doc_type,
                    confidence=1.0,
                    classified_by="format",
                    classification_evidence="same sha256 as an earlier file",
                    duplicate_of=original,
                    parent_doc_id=item.parent_doc_id,
                )
            )
            return
        classification = _classify(self.classifier, item.name, item.data)
        if classification.usage is not None:
            self.usage.append(classification.usage)
        doc_type = classification.doc_type
        self.seen[sha256] = (doc_id, doc_type)
        is_email = _suffix(item.name) in _EMAIL_SUFFIXES
        received_at: datetime | None = None
        if is_email:
            received_at = self._open_email(item, doc_id)
        self.documents.append(
            SourceDocument(
                doc_id=doc_id,
                sha256=sha256,
                doc_type=doc_type,
                file_name=item.name,
                method=_METHODS.get(_suffix(item.name), ExtractionMethod.NATIVE_TEXT),
                received_at=received_at,
            )
        )
        report = FileReport(
            file_name=item.name,
            doc_id=doc_id,
            sha256=sha256,
            size_bytes=len(item.data),
            doc_type=doc_type,
            confidence=classification.confidence,
            classified_by=classification.method,
            classification_evidence=classification.evidence,
            parent_doc_id=item.parent_doc_id,
        )
        if doc_type is DocType.UNKNOWN:
            reason = classification.reason or "the document type could not be told"
            self.unknown.append(
                UnknownDocument(
                    file_name=item.name,
                    doc_id=doc_id,
                    sha256=sha256,
                    reason=reason,
                    confidence=classification.confidence,
                )
            )
            self.issues.append(_issue(doc_id, "doc_type", "unknown", reason))
            self.files.append(report)
            return
        readers = _readers_for(doc_type, is_email, self.registry)
        if not self.registry.get(doc_type) and doc_type is not DocType.EMAIL:
            self.issues.append(
                _issue(doc_id, "document", "no_reader", f"no reader for {doc_type.value} yet")
            )
        context = ReadContext(
            file_name=item.name,
            doc_id=doc_id,
            sha256=sha256,
            doc_type=doc_type,
            package_type=self.package_type,
            fallback=self.fallback if _suffix(item.name) == ".pdf" else None,
        )
        meter = context.fallback.client.meter if context.fallback is not None else None
        usage_start = len(meter.records) if meter is not None else 0
        found = Extracted()
        for reader in readers:
            try:
                found.extend(reader.read(item.data, context))
            except Exception as error:  # one unreadable file never stops the package
                log.warning("reader %s failed on %s: %s", reader.name, doc_id, type(error).__name__)
                found.issues.append(
                    _issue(doc_id, reader.name, "reader_failed", type(error).__name__)
                )
        if meter is not None:
            found.model_usage.extend(meter.records[usage_start:])
        self._keep(found, doc_id)
        self.files.append(
            report.model_copy(
                update={"readers": [r.name for r in readers], "records": found.counts()}
            )
        )

    def _open_email(self, item: InputFile, doc_id: str) -> datetime | None:
        try:
            message = parse_mail(item.data, file_name=item.name, doc_id=doc_id)
        except MailError as error:
            self.issues.append(_issue(doc_id, "email", "unreadable", str(error)))
            return None
        self.issues.extend(message.issues)
        if item.parent_doc_id is None:
            self.messages.append(message)
        for number, attachment in enumerate(message.attachments, start=1):
            name = attachment.file_name or f"attachment-{number}"
            self.queue.append(InputFile(name=name, data=attachment.data, parent_doc_id=doc_id))
        return message.sent

    def _keep(self, found: Extracted, doc_id: str) -> None:
        self.usage.extend(found.model_usage)
        found.model_usage = []
        self.issues.extend(found.issues)
        found.issues = []
        for record in (*found.po_revisions, *found.submittal_revisions):
            tag = record.package_tag
            if tag is not None and not _same_package(tag.value, self.package_id):
                self.issues.append(
                    _issue(
                        doc_id,
                        "package_tag",
                        "other_package",
                        f"the document is for {tag.value}, not {self.package_id}; "
                        "its records are left out",
                    )
                )
                return
        self.extracted.extend(found)


def _infer_package_type(
    given: PackageType | None, package_id: str
) -> tuple[PackageType | None, str]:
    if given is not None:
        return given, f"{given.value}, given by the caller"
    from_tag = package_type_from_tag(package_id)
    if from_tag is not None:
        return from_tag, f"{from_tag.value}, named by the package tag {package_id}"
    return None, ""


def _from_documents(package_id: str, found: Sequence[PackageType]) -> tuple[PackageType, str]:
    types = sorted(set(found))
    if len(types) == 1:
        return (
            types[0],
            f"{types[0].value}, the attribute catalog that {len(found)} purchase order and "
            "submittal documents match",
        )
    if not types:
        raise PackageTypeError(
            f"the package type of {package_id} could not be inferred: the tag names no type "
            "and no purchase order or submittal matched an attribute catalog. Pass "
            "package_type."
        )
    raise PackageTypeError(
        f"the package type of {package_id} could not be inferred: documents match "
        f"{', '.join(t.value for t in types)}. Pass package_type."
    )


def _commercial(
    found: Sequence[CommercialStatus], issues: list[ExtractionIssue]
) -> CommercialStatus | None:
    """One commercial status from several documents, field by field; a field two
    documents state differently is left out with an issue."""
    if not found:
        return None
    if len(found) == 1:
        return found[0]

    def merged(name: str) -> Grounded[bool] | None:
        values: list[Grounded[bool]] = [
            value for status in found if (value := getattr(status, name)) is not None
        ]
        if len({v.value for v in values}) > 1:
            issues.append(
                _issue(found[0].doc_id, f"commercial.{name}", "conflicting", "documents disagree")
            )
            return None
        return values[0] if values else None

    return CommercialStatus(
        doc_id=found[0].doc_id,
        price_confirmed=merged("price_confirmed"),
        deposit_paid=merged("deposit_paid"),
    )


def _copy_stamps(
    stamps: Sequence[Stamp], originals: dict[str, str], issues: list[ExtractionIssue]
) -> list[Stamp]:
    """``stamps`` without the stamp of a scan set aside for its original, when it reads
    the same disposition as the original's stamp.

    The scan's stamp then adds nothing but OCR's misreadings (a revision it could not
    read, say). A scan whose stamp reads differently, or cannot be read, keeps it: the
    scan may carry a later stamp, and the rules must see both.
    """
    kept: list[Stamp] = []
    for stamp in stamps:
        original = originals.get(stamp.doc_id)
        theirs = [s for s in stamps if original is not None and s.doc_id == original]
        same = (
            stamp.disposition is not None
            and bool(theirs)
            and all(
                s.disposition is not None and s.disposition.value is stamp.disposition.value
                for s in theirs
            )
        )
        if original is not None and same:
            issues.append(
                _issue(
                    stamp.doc_id,
                    "stamp",
                    "copy",
                    f"the stamp reads as on {original}; that stamp is used",
                )
            )
            continue
        kept.append(stamp)
    return kept


def _own_deposits(
    found: Sequence[DepositConfirmation],
    orders: Sequence[PoRevision],
    issues: list[ExtractionIssue],
) -> list[CommercialStatus]:
    """The deposit confirmations that name one of the package's own orders.

    A confirmation for another order (one filed with the project, say) never counts for
    this package; it gets an issue so a person can see it was read and set aside.
    """
    own = {_key(order.po_number.value) for order in orders}
    kept: list[CommercialStatus] = []
    for confirmation in found:
        if _key(confirmation.po_number.value) in own:
            kept.append(confirmation.status)
        else:
            issues.append(
                _issue(
                    confirmation.status.doc_id,
                    "commercial.deposit_paid",
                    "other_order",
                    f"the deposit is for {confirmation.po_number.value}, "
                    "which is not an order of this package",
                )
            )
    return kept


def _schedule_key(activity: ScheduleActivity) -> tuple[bool, date, bool, str, int, str]:
    ros = _grounded_value(activity.ros_date)
    source = activity.name.evidence
    # When the dates agree, prefer the row-based source (XER) over its XML export.
    return (
        ros is None,
        ros or date.max,
        source.row is None,
        activity.doc_id,
        source.row or 0,
        source.locator or "",
    )


def _schedule(
    found: Sequence[ScheduleActivity], issues: list[ExtractionIssue]
) -> list[ScheduleActivity]:
    """Compare schedule exports within a package and cite conflicting on-site dates."""
    groups: dict[tuple[str, str], list[ScheduleActivity]] = {}
    for activity in found:
        package = _tag_key(activity.package_tag.value) if activity.package_tag else ""
        groups.setdefault((activity.activity_code, package), []).append(activity)
    kept: list[ScheduleActivity] = []
    repeated: Counter[tuple[str, str]] = Counter()
    for (code, _), copies in sorted(groups.items()):
        ordered = sorted(copies, key=_schedule_key)
        first, *others = ordered
        kept.append(first)
        dated = [ros for activity in ordered if (ros := activity.ros_date) is not None]
        dates = sorted({ros.value for ros in dated})
        if len(dates) > 1:
            shown = ", ".join(day.isoformat() for day in dates)
            issues.append(
                ExtractionIssue(
                    doc_id=first.doc_id,
                    field=_SCHEDULE_ROS_FIELD,
                    reason="conflicting",
                    detail=f"Activity {code} ({first.name.value}) has conflicting required-on-site "
                    f"dates ({shown}). {dates[0].isoformat()} is used provisionally.",
                    evidence=tuple(dict.fromkeys(ros.evidence for ros in dated)),
                )
            )
            continue
        for activity in others:
            if first.doc_id == activity.doc_id:
                issues.append(
                    _issue(
                        activity.doc_id,
                        "schedule.activity_code",
                        "duplicate",
                        f"activity {code} is listed more than once in this document",
                    )
                )
            else:
                repeated[activity.doc_id, first.doc_id] += 1
    for (doc_id, first_doc), count in sorted(repeated.items()):
        issues.append(
            _issue(
                doc_id,
                "schedule.activity_code",
                "duplicate",
                f"{count} activities are also in {first_doc}; that copy is used",
            )
        )
    return kept


def _key(*values: str) -> tuple[str, ...]:
    return tuple(" ".join(value.split()).casefold() for value in values)


def _revision_identity(record: PoRevision | SubmittalRevision) -> tuple[str, ...]:
    if isinstance(record, PoRevision):
        return _key("purchase_order", record.po_number.value, record.revision.value)
    return _key("submittal", record.submittal_number.value, record.revision.value)


def _grounded_value[T](field: Grounded[T] | None) -> T | None:
    return field.value if field is not None else None


def _po_copy_differences(scan: PoRevision, original: PoRevision) -> list[str]:
    def values(order: PoRevision) -> dict[str, object]:
        return {
            "status": _grounded_value(order.status),
            "execution": _grounded_value(order.executed),
            **{
                f"attributes.{key}": (_key(field.value), field.unit)
                for key, field in order.attributes.items()
            },
        }

    scanned, native = values(scan), values(original)
    return sorted(
        key for key in scanned.keys() | native.keys() if scanned.get(key) != native.get(key)
    )


def _prefer_text_layer[R: SubmittalRevision | PoRevision](
    found: Sequence[R],
    describe: Callable[[R], str],
    field_name: str,
    issues: list[ExtractionIssue],
    originals: dict[str, str] | None = None,
) -> list[R]:
    """``found`` without OCR copies of a revision that a text-layer document also gives.

    Preserve both PO records when their grounded release fields disagree or one copy
    leaves a field unread. Two copies read the same way (both native or both OCR) are
    kept so the rules see the repeat. ``originals`` maps each scan set aside to the
    document used instead.
    """
    native: dict[tuple[str, ...], list[R]] = {}
    for record in found:
        if record.revision.evidence.method not in {
            ExtractionMethod.OCR,
            ExtractionMethod.MODEL_EXTRACTED,
        }:
            native.setdefault(_revision_identity(record), []).append(record)
    kept: list[R] = []
    for record in found:
        candidates = native.get(_revision_identity(record), [])
        if record.revision.evidence.method is not ExtractionMethod.OCR or not candidates:
            kept.append(record)
            continue
        disagreements = sorted(
            {
                field
                for candidate in candidates
                if isinstance(record, PoRevision) and isinstance(candidate, PoRevision)
                for field in _po_copy_differences(record, candidate)
            }
        )
        if disagreements:
            kept.append(record)
            issues.append(
                _issue(
                    record.doc_id,
                    field_name,
                    "conflicting",
                    f"{describe(record)} does not agree with the text-layer copy on "
                    f"{', '.join(disagreements)}; both readings are kept",
                )
            )
            continue
        original = candidates[-1]
        issues.append(
            _issue(
                record.doc_id,
                field_name,
                "copy",
                f"{describe(record)} is also on file with a text layer in "
                f"{original.doc_id}; that copy is used",
            )
        )
        if originals is not None:
            originals[record.doc_id] = original.doc_id
    return kept


def ingest_package(
    files: Iterable[InputFile],
    *,
    project_id: str,
    package_id: str,
    as_of: datetime,
    package_type: PackageType | None = None,
    readers: ReaderRegistry = DEFAULT_READERS,
    classifier: Classifier | None = None,
    llm_client: ModelClient | None = None,
    synthetic_data: bool = False,
    owner_furnished: bool = False,
    description: str | None = None,
) -> IngestResult:
    """Read one package's files (and its project's files) into ``PackageRecords``.

    Raises :class:`PackageTypeError` when the package type is not given and cannot be
    inferred, and ``ValueError`` when ``as_of`` has no time zone.
    """
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of needs a time zone")
    chosen, basis = _infer_package_type(package_type, package_id)
    run = _Run(
        package_id=package_id,
        registry=readers,
        classifier=classifier or Classifier(),
        package_type=chosen,
        queue=list(files),
        fallback=ExtractionFallback.configured(llm_client),
    )
    index = 0
    while index < len(run.queue):
        item = run.queue[index]
        index += 1
        if index > MAX_FILES:
            run.issues.append(
                _issue("ingest", "files", "too_many", f"only the first {MAX_FILES} files are read")
            )
            break
        run.read(item)
    if chosen is None:
        chosen, basis = _from_documents(package_id, run.extracted.package_types)
    found = run.extracted
    issues = run.issues
    originals: dict[str, str] = {}
    submittal_revisions = _prefer_text_layer(
        found.submittal_revisions,
        lambda r: f"revision {r.revision.value} of {r.submittal_number.value}",
        "submittal_revision",
        issues,
        originals,
    )
    po_revisions = _prefer_text_layer(
        found.po_revisions,
        lambda r: f"revision {r.revision.value} of {r.po_number.value}",
        "po_revision",
        issues,
    )
    issues.extend(
        read_email_release_notices(
            [m for m in run.messages if m.sent is None or m.sent <= as_of],
            identifiers=[package_id, *(po.po_number.value for po in po_revisions)],
        )
    )
    commercial = _commercial(
        [*found.commercial, *_own_deposits(found.deposits, po_revisions, issues)], issues
    )
    records = PackageRecords(
        project_id=project_id,
        package_id=package_id,
        package_type=chosen,
        owner_furnished=owner_furnished,
        description=description,
        as_of=as_of,
        synthetic_data=synthetic_data,
        documents=run.documents,
        po_revisions=po_revisions,
        submittal_revisions=submittal_revisions,
        transmittals=found.transmittals,
        stamps=_copy_stamps(found.stamps, originals, issues),
        review_notes=found.review_notes,
        note_closures=found.note_closures,
        authority_entries=found.authority_entries,
        delegations=found.delegations,
        contract_clauses=found.contract_clauses,
        addenda=found.addenda,
        release_authorizations=found.release_authorizations,
        commercial=commercial,
        quotes=found.quotes,
        schedule_activities=_schedule(found.schedule_activities, issues),
        issues=issues,
    )
    log.info(
        "ingested %s/%s: %d files, %d unknown, %d issues",
        project_id,
        package_id,
        len(run.files),
        len(run.unknown),
        len(issues),
    )
    return IngestResult(
        records=records,
        documents=run.documents,
        files=run.files,
        issues=issues,
        unknown=run.unknown,
        package_type_basis=basis,
        model_usage=run.usage,
    )


# --- Tool 1 --------------------------------------------------------------------------


def _record_counts(result: IngestResult) -> dict[str, int]:
    totals: dict[str, int] = {}
    for report in result.files:
        for kind, count in report.records.items():
            totals[kind] = totals.get(kind, 0) + count
    return totals


def ingest_envelope(result: IngestResult, *, run_id: str, timing_ms: int = 0) -> Envelope:
    """The ``releasegate/1.0`` envelope of an ingestion run.

    ``needs_human`` when a file could not be classified or schedule copies disagree on
    a required-on-site date. Confidence is the share of distinct files classified from
    their own text.
    """
    records = result.records
    distinct = [f for f in result.files if f.duplicate_of is None]
    classified = [f for f in distinct if f.doc_type is not DocType.UNKNOWN]
    duplicates = [f for f in result.files if f.duplicate_of is not None]
    confidence = round(len(classified) / len(distinct), 3) if distinct else 0.0
    counts = _record_counts(result)
    findings = [
        Finding(
            rule="ingest.classification",
            status=RuleStatus.UNRESOLVED,
            code="ingest.unknown_document",
            detail=f"{doc.file_name} ({doc.doc_id}) was not read: {doc.reason}",
        )
        for doc in result.unknown
    ]
    handoffs: list[Handoff] = []
    if result.unknown:
        names = ", ".join(doc.file_name for doc in result.unknown)
        handoffs.append(
            Handoff(
                role=Role.DOCUMENT_CONTROLLER,
                reason=f"{len(result.unknown)} file(s) could not be classified: {names}",
                evidence_needed="A readable copy of each file (a native PDF or a clear rescan), "
                "or a note saying what each document is.",
                question=f"What are {names}, and is there a readable copy?",
            )
        )
    schedule_conflicts = [
        issue
        for issue in result.issues
        if issue.field == _SCHEDULE_ROS_FIELD and issue.reason == "conflicting"
    ]
    for conflict in schedule_conflicts:
        detail = conflict.detail or "Schedule copies disagree on a required-on-site date."
        findings.append(
            Finding(
                rule="ingest.schedule",
                status=RuleStatus.UNRESOLVED,
                code="ingest.schedule_ros_conflict",
                detail=detail,
                evidence=list(conflict.evidence),
            )
        )
        handoffs.append(
            Handoff(
                role=Role.SCHEDULER,
                reason=detail,
                evidence_needed="The current schedule export showing the governing "
                "required-on-site date for the cited activity.",
                rule="ingest.schedule",
            )
        )
    read = ", ".join(f"{count} {kind.replace('_', ' ')}" for kind, count in sorted(counts.items()))
    summary = (
        f"Read {len(classified)} of {len(distinct)} distinct files for "
        f"{records.project_id}/{records.package_id} ({records.package_type.value}): "
        f"{read or 'no records'}."
    )
    if duplicates:
        summary += f" {len(duplicates)} duplicate upload(s) were recognized by hash."
    if result.unknown:
        summary += f" {len(result.unknown)} file(s) need a person."
    if schedule_conflicts:
        summary += (
            f" {len(schedule_conflicts)} required-on-site date conflict(s) need confirmation."
        )
    return Envelope(
        tool=ToolName.INGEST_DOCUMENTS,
        run_id=run_id,
        as_of=records.as_of,
        project_id=records.project_id,
        package_id=records.package_id,
        synthetic_data=records.synthetic_data,
        status=EnvelopeStatus.NEEDS_HUMAN if handoffs else EnvelopeStatus.OK,
        confidence=confidence,
        confidence_basis=[
            f"{len(classified)} of {len(distinct)} distinct files classified from their own text",
            "every kept value passed the grounding guard; dropped values are listed as issues",
        ],
        summary=summary,
        findings=findings,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result={
            "package_type": records.package_type.value,
            "package_type_basis": result.package_type_basis,
            "files": len(result.files),
            "duplicates": len(duplicates),
            "unknown": len(result.unknown),
            "issues": len(result.issues),
            "records": counts,
        },
        model_usage=result.model_usage,
        timing_ms=timing_ms,
    )


def ingest_documents(
    files: Iterable[InputFile],
    *,
    project_id: str,
    package_id: str,
    as_of: datetime,
    package_type: PackageType | None = None,
    readers: ReaderRegistry = DEFAULT_READERS,
    classifier: Classifier | None = None,
    llm_client: ModelClient | None = None,
    synthetic_data: bool = False,
    run_id: str | None = None,
) -> IngestedDocuments:
    """Tool 1: ingest the files and return the envelope with the records."""
    started = time.perf_counter()
    result = ingest_package(
        files,
        project_id=project_id,
        package_id=package_id,
        as_of=as_of,
        package_type=package_type,
        readers=readers,
        classifier=classifier,
        llm_client=llm_client,
        synthetic_data=synthetic_data,
    )
    elapsed = int((time.perf_counter() - started) * 1000)
    envelope = ingest_envelope(result, run_id=run_id or new_id(IdPrefix.RUN), timing_ms=elapsed)
    return IngestedDocuments(envelope=envelope, result=result)


__all__ = [
    "MAX_FILES",
    "TAG_WORDS",
    "FileReport",
    "IngestResult",
    "IngestedDocuments",
    "InputFile",
    "PackageTypeError",
    "UnknownDocument",
    "ingest_documents",
    "ingest_envelope",
    "ingest_package",
    "package_type_from_tag",
]
