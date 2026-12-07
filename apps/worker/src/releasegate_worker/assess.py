"""Assess one package from its files in a single call (``assess_package``).

The caller hands over a package's documents and its project's documents, as they would
upload them. The engine then runs every step a buyer's question needs, in order:

1. ``ingest_documents`` (tool 1) reads, classifies and cites every file;
2. ``check_release_readiness`` (tool 6) resolves the controlling records and runs tools
   2 to 5 and rules R1 to R10;
3. ``match_configuration`` (tool 3) is returned on its own as well, so the two sides of a
   changed attribute can be shown together;
4. ``compute_release_window`` (tool 7) gives the latest safe release date;
5. ``draft_actions`` (tool 9) drafts the requests the results call for. Nothing is sent.

Every step returns the same ``releasegate/1.0`` envelope its own tool returns. A step
that cannot run says why, and the decision never falls back to ``ready``: the decision
is the readiness envelope's status, and only rule R1 to R10 results produce it.
"""

from __future__ import annotations

import re
import time
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from releasegate_actions.engine import DraftInputError, draft_actions
from releasegate_core.drafts import DraftRequest
from releasegate_core.enums import (
    DocType,
    EnvelopeStatus,
    ExtractionMethod,
    PackageType,
    RuleStatus,
)
from releasegate_core.envelope import Envelope, ModelUsage
from releasegate_core.evidence import Evidence, Finding
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy
from releasegate_core.records import ExtractionIssue, PackageRecords
from releasegate_docai.classify import Classifier
from releasegate_docai.ingest import (
    DEFAULT_READERS,
    Extracted,
    InputFile,
    ReadContext,
    Reader,
    ingest_envelope,
    ingest_package,
)
from releasegate_docai.ingest.pipeline import FileReport, UnknownDocument
from releasegate_docai.pages import read_pdf
from releasegate_rules.configuration import configuration_envelope, match_configuration
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.readiness import check_release_readiness
from releasegate_schedule.window import WindowInputError, compute_release_window

_OWNER_FURNISHED = re.compile(r"\b(?:OFCI|owner[\s-]+furnished)\b", re.IGNORECASE)
_FURNISHING_DOCUMENTS = (DocType.PURCHASE_ORDER, DocType.SUBMITTAL, DocType.QUOTE)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PackageAssessment(_Model):
    """Everything the engine says about one package, from its files."""

    synthetic_data: bool
    project_id: str
    package_id: str
    package_type: str
    as_of: datetime
    decision: EnvelopeStatus
    """The readiness verdict: ``ready``, ``ready_partial``, ``blocked`` or ``needs_human``."""
    summary: str
    ingest: Envelope
    files: list[FileReport] = Field(default_factory=list[FileReport])
    unknown: list[UnknownDocument] = Field(default_factory=list[UnknownDocument])
    issues: list[ExtractionIssue] = Field(default_factory=list[ExtractionIssue])
    readiness: Envelope
    configuration: Envelope
    window: Envelope | None = None
    window_error: str | None = None
    """Why no window could be computed, when ``window`` is ``None``."""
    drafts: Envelope | None = None
    drafts_error: str | None = None
    timing_ms: int
    model_usage: list[ModelUsage] = Field(default_factory=list[ModelUsage])
    """Every model call of every step."""
    model_cost_usd: float
    records: PackageRecords | None = Field(default=None, exclude=True)


class PackageVerdicts(_Model):
    """The decision envelopes for one set of records."""

    readiness: Envelope
    configuration: Envelope
    window: Envelope | None = None
    window_error: str | None = None


def decide_records(records: PackageRecords, policy: Policy) -> PackageVerdicts:
    """Readiness, the configuration match and the release window for ``records``."""
    readiness = check_release_readiness(records, policy)
    controlling = resolve_controlling_records(records, policy)
    configuration = configuration_envelope(
        match_configuration(records, controlling, policy),
        run_id=new_id(IdPrefix.RUN),
        synthetic_data=records.synthetic_data or policy.synthetic,
    )
    window: Envelope | None = None
    window_error: str | None = None
    try:
        window = compute_release_window(records, policy, readiness=readiness)
    except WindowInputError as error:
        window_error = str(error)
    return PackageVerdicts(
        readiness=readiness, configuration=configuration, window=window, window_error=window_error
    )


def _furnishing_reader(citations: dict[str, Evidence]) -> Reader:
    def read(data: bytes, context: ReadContext) -> Extracted:
        for page in read_pdf(data):
            for line in page.lines():
                printed = " ".join(word.text for word in line)
                if _OWNER_FURNISHED.search(printed):
                    citations[context.doc_id] = Evidence(
                        doc_id=context.doc_id,
                        sha256=context.sha256,
                        page=page.number,
                        bbox=(
                            min(w.bbox[0] for w in line),
                            min(w.bbox[1] for w in line),
                            max(w.bbox[2] for w in line),
                            max(w.bbox[3] for w in line),
                        ),
                        quote=printed,
                        method=(
                            ExtractionMethod.OCR
                            if page.source == "ocr"
                            else ExtractionMethod.NATIVE_TEXT
                        ),
                    )
                    return Extracted()
        return Extracted()

    return Reader("owner_furnished", read)


def _furnishing_finding(records: PackageRecords, citations: dict[str, Evidence]) -> Finding | None:
    # Ingestion has scoped the orders and submittals to the package. Shared quotes
    # need a matching printed tag before they can set the package flag.
    package = re.sub(r"[^A-Z0-9]", "", records.package_id.upper())
    documents = {r.doc_id for r in (*records.po_revisions, *records.submittal_revisions)}
    documents.update(
        q.doc_id
        for q in records.quotes
        if q.package_tag is not None
        and re.sub(r"[^A-Z0-9]", "", q.package_tag.value.upper()) == package
    )
    evidence = [citation for doc_id, citation in citations.items() if doc_id in documents]
    if not evidence:
        return None
    return Finding(
        rule="owner_furnished",
        status=RuleStatus.PASS,
        code="owner_furnished_from_files",
        detail="The package is treated as owner-furnished because its source documents say OFCI "
        "or owner-furnished.",
        evidence=evidence,
    )


def assess_package(
    files: list[InputFile],
    *,
    project_id: str,
    package_id: str,
    as_of: datetime,
    policy: Policy,
    package_type: PackageType | None = None,
    classifier: Classifier | None = None,
    synthetic_data: bool = False,
    owner_furnished: bool | None = None,
) -> PackageAssessment:
    """Ingest ``files`` and decide the package under ``policy``.

    Raises ``releasegate_docai.ingest.PackageTypeError`` when the package type cannot be
    told from the tag, the documents or ``package_type``, and ``ValueError`` when the
    records cannot be decided.
    """
    if policy.project_id != project_id.strip().upper():
        raise ValueError(f"The policy is for project {policy.project_id}, not {project_id!r}.")
    started = time.perf_counter()
    citations: dict[str, Evidence] = {}
    readers = DEFAULT_READERS.copy()
    if owner_furnished is None:
        reader = _furnishing_reader(citations)
        for doc_type in _FURNISHING_DOCUMENTS:
            readers[doc_type] = (*readers[doc_type], reader)
    ingested = ingest_package(
        files,
        project_id=project_id,
        package_id=package_id,
        as_of=as_of,
        package_type=package_type,
        classifier=classifier,
        synthetic_data=synthetic_data,
        readers=readers,
        owner_furnished=owner_furnished is True,
    )
    records = ingested.records
    furnishing = _furnishing_finding(records, citations)
    if furnishing is not None:
        records = records.model_copy(update={"owner_furnished": True})
        ingested = ingested.model_copy(update={"records": records})
    intake = ingest_envelope(
        ingested, run_id=new_id(IdPrefix.RUN), timing_ms=int((time.perf_counter() - started) * 1000)
    )
    verdicts = decide_records(records, policy)
    readiness = verdicts.readiness
    if furnishing is not None:
        readiness = readiness.model_copy(
            update={
                "summary": f"{readiness.summary} {furnishing.detail}",
                "findings": [*readiness.findings, furnishing],
            }
        )
    envelopes = [e for e in (readiness, verdicts.configuration, verdicts.window) if e is not None]
    drafts: Envelope | None = None
    drafts_error: str | None = None
    try:
        drafts = draft_actions(DraftRequest(envelopes=envelopes), verified_assessment=True)
    except DraftInputError as error:
        drafts_error = str(error)
    usage = list(ingested.model_usage) + [
        u for e in (*envelopes, drafts) if e is not None for u in e.model_usage
    ]
    return PackageAssessment(
        synthetic_data=records.synthetic_data or policy.synthetic,
        project_id=records.project_id,
        package_id=records.package_id,
        package_type=records.package_type.value,
        as_of=records.as_of,
        decision=readiness.status,
        summary=readiness.summary,
        ingest=intake,
        files=list(ingested.files),
        unknown=list(ingested.unknown),
        issues=list(ingested.issues),
        readiness=readiness,
        configuration=verdicts.configuration,
        window=verdicts.window,
        window_error=verdicts.window_error,
        drafts=drafts,
        drafts_error=drafts_error,
        timing_ms=int((time.perf_counter() - started) * 1000),
        model_usage=usage,
        model_cost_usd=round(sum(u.cost_usd for u in usage), 6),
        records=records,
    )


__all__ = ["PackageAssessment", "PackageVerdicts", "assess_package", "decide_records"]
