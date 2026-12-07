"""The ReleaseGate MCP server: the specialists that exist today, as read-only tools.

Document tools read files sent as base64; ``ingest_documents`` reads a whole package's
files into a ``PackageRecords`` snapshot. Package tools take a ``PackageRecords``
snapshot, load the project's release policy, resolve the controlling records and run
one specialist; each returns the ``releasegate/1.0`` envelope its own tests check.
``check_release_readiness`` runs tools 2 to 5 and every registered rule R1 to R10 and
returns the release decision.
``compute_release_window`` reads the same snapshot, and ``rank_release_priority`` ranks
readiness verdicts and windows across projects.
``draft_actions`` turns those envelopes into drafts for a person to review and send, and
``calendar_events`` lists their due dates and release dates.
Graph tools read the evidence graph from Neo4j when it is configured, otherwise from
the project folders. No tool writes, sends or contacts anyone.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel, ConfigDict, Field

from releasegate_actions.calendar import calendar_events
from releasegate_actions.engine import DraftInputError, draft_actions
from releasegate_actions.executive_brief import BriefInputError, executive_brief
from releasegate_actions.release_evidence import PacketInputError, release_evidence_packet
from releasegate_actions.revision_comparison import RevisionComparisonError, compare_revisions
from releasegate_core.calendar import MAX_CALENDAR_ENVELOPES, CalendarRequest, CalendarResult
from releasegate_core.drafts import MAX_DRAFT_ENVELOPES, DraftRequest
from releasegate_core.enums import DocType, PackageType
from releasegate_core.envelope import Envelope
from releasegate_core.executive_brief import (
    MAX_BRIEF_ENVELOPES,
    ExecutiveBrief,
    ExecutiveBriefRequest,
)
from releasegate_core.ids import IdPrefix, content_id, new_id
from releasegate_core.lead_time import (
    MAX_LEAD_TIME_RECORDS,
    LeadTimeRequest,
    LeadTimeResult,
    PackageRef,
)
from releasegate_core.policy import Policy, PolicyError, load_policy
from releasegate_core.priority import MAX_PRIORITY_ENVELOPES
from releasegate_core.records import ExtractionIssue, PackageRecords, PoRevision
from releasegate_core.release_evidence import ReleaseEvidencePacket, ReleaseEvidenceRequest
from releasegate_core.revision_comparison import RevisionComparison, RevisionComparisonRequest
from releasegate_docai.classify import ACCEPT, Classification, Classifier
from releasegate_docai.extract.po import read_purchase_order
from releasegate_docai.ingest import (
    IngestedDocuments,
    InputFile,
    PackageTypeError,
    ingest_documents,
)
from releasegate_graph.insights import (
    GraphStats,
    PersonActivity,
    VendorExposure,
    VendorScorecard,
)
from releasegate_graph.model import Graph, GraphNode
from releasegate_graph.store import GraphStore
from releasegate_mcp import __version__
from releasegate_mcp.graph_source import FolderGraph, GraphSource
from releasegate_mcp.settings import McpSettings
from releasegate_rules.authority import authority_envelope, check_authority
from releasegate_rules.configuration import configuration_envelope, match_configuration
from releasegate_rules.controlling import controlling_envelope, resolve_controlling_records
from releasegate_rules.notes import notes_envelope, track_review_notes
from releasegate_schedule.lead_time import LeadTimeInputError, estimate_lead_time
from releasegate_schedule.priority import PriorityInputError, rank_release_priority
from releasegate_schedule.window import WindowInputError, compute_release_window
from releasegate_worker.assess import PackageAssessment, assess_package
from releasegate_worker.readiness import unverified_readiness

log = logging.getLogger(__name__)

MAX_FILE_BYTES = 20 * 1024 * 1024
"""Largest document a tool reads, decoded."""
_MAX_BASE64 = (MAX_FILE_BYTES + 2) // 3 * 4
MAX_INGEST_FILES = 100
"""Most files one ``ingest_documents`` call reads."""
MAX_INGEST_BYTES = 60 * 1024 * 1024
"""Most bytes, decoded, one ``ingest_documents`` call reads."""

INSTRUCTIONS = """\
ReleaseGate decides whether a long-lead electrical equipment package (switchgear,
transformers, generators, UPS and similar) may be released to manufacture.

To answer "can I release this package?" from its files, call assess_package once with
the package's documents and its project's documents. It reads and cites every file,
decides readiness under rules R1 to R10, compares the purchase order with the approved
submittal, computes the release window and drafts the requests the result calls for.
The other tools run one step each, for a caller that wants to chain them itself.

Document tools read one file: classify_document says what it is, and
extract_purchase_order reads a purchase order and keeps only values printed on it.
ingest_documents reads all of one package's files (and its project's files) into a
PackageRecords snapshot for the package tools; every value cites the document that
prints it, and files it cannot classify are listed for a person.

Package tools take a PackageRecords snapshot of one package and return a
releasegate/1.0 envelope with findings, verbatim citations, a confidence computed from
evidence, and a hand-off naming who must act when the answer is needs_human or blocked.
Use resolve_controlling_records, match_configuration, check_authority and
track_review_notes to inspect records. check_release_readiness returns needs_human
for caller-supplied snapshots and asks for the original files. assess_package checks
the rules R1 to R10 on server-ingested files and returns the cited rule-by-rule proof.

compute_release_window takes the same snapshot, and optionally the package's readiness
verdict, and returns the latest safe release date (conservative and optimistic), the
slack in days and every input with its source. A quote that does not say what starts
its lead-time clock, or whether its weeks are calendar or working weeks, comes back as
needs_human with the exact question for the supplier. rank_release_priority takes the
readiness verdicts and release windows of any packages, across projects, and ranks them
with the next action, the role that owns it and the date it is due.

draft_actions takes the envelopes of one package and drafts what they call for: a
resubmittal request to the supplier, approval requests, RFIs, and a release letter only
from a ready verdict with nothing open. Every point cites its source. Drafts are never
sent: a person reviews, approves and sends them.

calendar_events takes envelopes from any packages of a project and lists their dates:
each hand-off's due date for the role that must act, and each release window's latest
and optimistic release dates with the days left. Every date cites its evidence.

Graph tools read the evidence graph that links documents, purchase order revisions,
vendors and people across projects.

Project data on this server is synthetic. Every tool is read-only.
"""

_READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False, idempotent_hint=True)

Base64File = Annotated[
    str,
    Field(
        min_length=4,
        max_length=_MAX_BASE64,
        description="The file's bytes, base64-encoded. At most 20 MB once decoded.",
    ),
]
FileName = Annotated[
    str,
    Field(
        min_length=1,
        max_length=255,
        description="The file name with its extension, e.g. PO-ALPHA-1001_rev3.pdf. "
        "The classifier reads cues from it.",
    ),
]


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


class DocumentClassification(_Out):
    """What one document is, with the words that show it."""

    file_name: str
    doc_id: str
    sha256: str
    size_bytes: int
    classification: Classification
    needs_human: bool = Field(description="True when the type is unknown or uncertain.")


class GroundingCounts(_Out):
    proposed: dict[str, int]
    kept: dict[str, int]
    dropped: dict[str, int]


class PurchaseOrderReading(_Out):
    """A purchase order revision read from one PDF, every value grounded in its text."""

    file_name: str
    doc_id: str
    sha256: str
    status: Literal["read", "needs_human"]
    reason: str | None = None
    record: PoRevision | None
    issues: list[ExtractionIssue]
    grounding: GroundingCounts
    package_type: PackageType | None


class UploadedFile(BaseModel):
    """One file for ingest_documents."""

    model_config = ConfigDict(extra="forbid")

    file_name: FileName
    content_base64: Base64File


class GraphOverview(_Out):
    source: Literal["neo4j", "project_folders"]
    projects: list[str]
    stats: GraphStats


def _decode(content_base64: str) -> bytes:
    try:
        data = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ToolError("content_base64 is not valid base64.") from error
    if not data:
        raise ToolError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise ToolError("The file is larger than 20 MB.")
    return data


def _timed(envelope: Envelope, started: float) -> Envelope:
    elapsed = int((time.perf_counter() - started) * 1000)
    return envelope.model_copy(update={"timing_ms": elapsed})


class ReleaseGateTools:
    """Policy loading and the graph source, shared by every tool of one server."""

    def __init__(self, settings: McpSettings, graph: GraphSource | None = None) -> None:
        self.settings = settings
        self.classifier = Classifier()
        self._policies: dict[str, Policy] = {}
        store = GraphStore.from_settings(settings) if graph is None else None
        self.graph_source: Literal["neo4j", "project_folders"] = (
            "neo4j" if store is not None else "project_folders"
        )
        self.graph: GraphSource = graph or store or FolderGraph(settings.corpus_dir)

    def policy(self, project_id: str) -> Policy:
        """The release policy of ``project_id``, loaded once from ``policies_dir``."""
        key = project_id.strip().lower()
        if key not in self._policies:
            if not key.replace("-", "").replace("_", "").isalnum():
                raise ToolError(f"{project_id!r} is not a project id.")
            path = self.settings.policies_dir / f"{key}.yaml"
            if not path.is_file():
                raise ToolError(
                    f"No release policy for project {project_id!r} on this server, so its "
                    "records cannot be checked. A person must add policies/"
                    f"{key}.yaml."
                )
            try:
                policy = load_policy(path, relative_to=self.settings.policies_dir.parent)
            except PolicyError as error:
                raise ToolError(f"The policy for {project_id!r} is invalid: {error}") from error
            if policy.project_id != project_id.strip().upper():
                raise ToolError(
                    f"policies/{key}.yaml is for project {policy.project_id}, not {project_id!r}."
                )
            self._policies[key] = policy
        return self._policies[key]

    def ask_graph[T](self, question: Callable[[], T]) -> T:
        try:
            return question()
        except FileNotFoundError as error:
            raise ToolError(f"The evidence graph is not available: {error}.") from error
        except (DriverError, Neo4jError, OSError) as error:
            log.warning("graph query failed: %s", type(error).__name__)
            raise ToolError("The graph database did not answer. Try again later.") from error


def build_server(
    settings: McpSettings | None = None, *, graph: GraphSource | None = None, warm: bool = False
) -> MCPServer:
    """The MCP server with every tool registered. ``graph`` replaces the graph source;
    ``warm`` projects the project folders in the background when no Neo4j is set."""
    tools = ReleaseGateTools(settings or McpSettings(), graph)
    if warm and isinstance(tools.graph, FolderGraph):
        tools.graph.warm()
    mcp = MCPServer(
        "releasegate",
        title="ReleaseGate",
        description="Release-to-manufacture checks for long-lead electrical equipment.",
        instructions=INSTRUCTIONS,
        version=__version__,
    )

    # Document tools -------------------------------------------------------------------

    @mcp.tool(title="Classify a project document", annotations=_READ_ONLY)
    def classify_document(
        file_name: FileName, content_base64: Base64File
    ) -> DocumentClassification:
        """Say what one project document is: purchase order, submittal, review stamp,
        transmittal, authority matrix, contract, email, schedule and so on. Rules read the
        file name and the text; the answer quotes the words that decided it. A scan with no
        text layer comes back as unknown with needs_human set."""
        data = _decode(content_base64)
        sha256 = hashlib.sha256(data).hexdigest()
        result = tools.classifier.classify(file_name, data)
        return DocumentClassification(
            file_name=file_name,
            doc_id=content_id(sha256),
            sha256=sha256,
            size_bytes=len(data),
            classification=result,
            needs_human=result.doc_type is DocType.UNKNOWN or result.confidence < ACCEPT,
        )

    @mcp.tool(title="Read a purchase order", annotations=_READ_ONLY)
    def extract_purchase_order(
        file_name: FileName,
        content_base64: Base64File,
        package_type: Annotated[
            PackageType | None,
            Field(description="The equipment type, when known; chooses the attribute catalog."),
        ] = None,
    ) -> PurchaseOrderReading:
        """Read one purchase order revision from a PDF with a text layer: number, revision,
        date, status, whether it is executed, supersession, total and lines. A value is
        kept only when it is printed in the document; every kept value cites its page,
        box and quote. Dropped values are listed as issues. Put the record into a
        PackageRecords snapshot to use it with the package tools."""
        data = _decode(content_base64)
        sha256 = hashlib.sha256(data).hexdigest()
        doc_id = content_id(sha256)
        try:
            read = read_purchase_order(
                data, doc_id=doc_id, sha256=sha256, package_type=package_type
            )
        except ValueError as error:
            raise ToolError(
                "The file could not be read as a PDF with a text layer. A scan needs OCR "
                "or a person."
            ) from error
        reason = None
        if read.record is None:
            reason = "the purchase order number or revision could not be read from the text"
        return PurchaseOrderReading(
            file_name=file_name,
            doc_id=doc_id,
            sha256=sha256,
            status="read" if read.record is not None else "needs_human",
            reason=reason,
            record=read.record,
            issues=read.issues,
            grounding=GroundingCounts(
                proposed=dict(read.report.proposed),
                kept=dict(read.report.kept),
                dropped=dict(read.report.dropped),
            ),
            package_type=read.package_type,
        )

    @mcp.tool(name="ingest_documents", title="Ingest a package's documents", annotations=_READ_ONLY)
    def ingest_documents_tool(
        project_id: Annotated[str, Field(min_length=1, max_length=64, description="e.g. ALPHA")],
        package_id: Annotated[
            str, Field(min_length=1, max_length=64, description="The package tag, e.g. SWGR-A")
        ],
        as_of: Annotated[
            datetime,
            Field(description="The moment the records describe, with a time zone."),
        ],
        files: Annotated[
            list[UploadedFile],
            Field(
                min_length=1,
                max_length=MAX_INGEST_FILES,
                description="The package's files and its project's files (contract, "
                "authority matrix, schedule): PDF, .eml/.msg, .xlsx/.csv, .xer/.xml.",
            ),
        ],
        package_type: Annotated[
            PackageType | None,
            Field(
                description="The equipment type. Optional when the tag names it (SWGR, "
                "SWBD, XFMR, GEN, UPS, PDU, ATS) or the documents' attribute tables do."
            ),
        ] = None,
        synthetic_data: Annotated[
            bool, Field(description="True when the files are synthetic test documents.")
        ] = False,
    ) -> IngestedDocuments:
        """Tool 1. Read one package's documents into a PackageRecords snapshot: purchase
        order revisions, submittal revisions, review stamps, transmittals, numbered review
        notes and the emails or letters that close them or keep them open. Each file is
        hashed (a second copy of the same bytes is listed as a duplicate and read once),
        classified from its own text, and read by the extractors for its type. A value is
        kept only when the document prints it, and cites page and box or email part with
        the quote. Unknown files are listed and not read, with a hand-off. Pass the
        returned result.records to the package tools."""
        if as_of.tzinfo is None:
            raise ToolError("as_of needs a time zone, e.g. 2026-12-07T12:00:00Z.")
        uploads: list[InputFile] = []
        total = 0
        for upload in files:
            data = _decode(upload.content_base64)
            total += len(data)
            if total > MAX_INGEST_BYTES:
                raise ToolError("The files are larger than 60 MB together.")
            uploads.append(InputFile(name=upload.file_name, data=data))
        try:
            return ingest_documents(
                uploads,
                project_id=project_id,
                package_id=package_id,
                as_of=as_of,
                package_type=package_type,
                classifier=tools.classifier,
                synthetic_data=synthetic_data,
            )
        except PackageTypeError as error:
            raise ToolError(str(error)) from error

    @mcp.tool(
        name="assess_package",
        title="Assess a package from its files",
        annotations=_READ_ONLY,
    )
    def assess_package_tool(
        project_id: Annotated[str, Field(min_length=1, max_length=64, description="e.g. ALPHA")],
        package_id: Annotated[
            str, Field(min_length=1, max_length=64, description="The package tag, e.g. SWGR-A")
        ],
        as_of: Annotated[
            datetime,
            Field(description="The moment to decide for, with a time zone."),
        ],
        files: Annotated[
            list[UploadedFile],
            Field(
                min_length=1,
                max_length=MAX_INGEST_FILES,
                description="The package's files and its project's files (contract, "
                "authority matrix, schedule): PDF, .eml/.msg, .xlsx/.csv, .xer/.xml.",
            ),
        ],
        package_type: Annotated[
            PackageType | None,
            Field(
                description="The equipment type. Optional when the tag names it (SWGR, "
                "SWBD, XFMR, GEN, UPS, PDU, ATS) or the documents' attribute tables do."
            ),
        ] = None,
        synthetic_data: Annotated[
            bool, Field(description="True when the files are synthetic test documents.")
        ] = False,
        owner_furnished: Annotated[
            bool | None, Field(description="OFCI flag. When omitted, use the package documents.")
        ] = None,
    ) -> PackageAssessment:
        """Can this package be released to manufacture? One call from the files to the
        answer: reads and cites every file (tool 1), decides readiness under rules R1 to
        R10 (tool 6: ready, ready_partial, blocked or needs_human, with every failing or
        unresolved rule, its verbatim citations and the role that must act), compares the
        controlling purchase order with the approved submittal (tool 3), computes the
        latest safe release date (tool 7) and drafts the requests the result calls for
        (tool 9; nothing is sent). Returns each step's releasegate/1.0 envelope, the
        files it could not read, the total time and the model cost. Answers ready only
        when every rule passes with cited evidence."""
        if as_of.tzinfo is None:
            raise ToolError("as_of needs a time zone, e.g. 2026-12-07T12:00:00Z.")
        policy = tools.policy(project_id)
        uploads: list[InputFile] = []
        total = 0
        for upload in files:
            data = _decode(upload.content_base64)
            total += len(data)
            if total > MAX_INGEST_BYTES:
                raise ToolError("The files are larger than 60 MB together.")
            uploads.append(InputFile(name=upload.file_name, data=data))
        try:
            return assess_package(
                uploads,
                project_id=project_id,
                package_id=package_id,
                as_of=as_of,
                policy=policy,
                package_type=package_type,
                classifier=tools.classifier,
                synthetic_data=synthetic_data,
                owner_furnished=owner_furnished,
            )
        except PackageTypeError as error:
            raise ToolError(str(error)) from error
        except ValueError as error:
            raise ToolError(f"The package cannot be decided: {error}") from error

    # Package tools --------------------------------------------------------------------

    @mcp.tool(
        name="resolve_controlling_records",
        title="Resolve the controlling records",
        annotations=_READ_ONLY,
    )
    def resolve_controlling_records_tool(records: PackageRecords) -> Envelope:
        """Tool 2. Work out which purchase order revision and which submittal revision
        control the package as of records.as_of, and which stamps apply to the reviewed
        submittal. Ambiguous or missing chains come back as needs_human with a hand-off."""
        started = time.perf_counter()
        policy = tools.policy(records.project_id)
        result = resolve_controlling_records(records, policy)
        envelope = controlling_envelope(
            result, run_id=new_id(IdPrefix.RUN), synthetic_data=records.synthetic_data
        )
        return _timed(envelope, started)

    @mcp.tool(
        name="match_configuration",
        title="Compare PO and approved submittal",
        annotations=_READ_ONLY,
    )
    def match_configuration_tool(records: PackageRecords) -> Envelope:
        """Tool 3. Compare each release-critical attribute (voltage, ampacity, short-circuit
        rating, enclosure and so on) of the controlling purchase order with the approved
        submittal, after unit normalization. A mismatch fails with a hand-off to the
        engineer of record; an attribute stated on only one side is unresolved."""
        started = time.perf_counter()
        policy = tools.policy(records.project_id)
        controlling = resolve_controlling_records(records, policy)
        result = match_configuration(records, controlling, policy)
        envelope = configuration_envelope(
            result, run_id=new_id(IdPrefix.RUN), synthetic_data=records.synthetic_data
        )
        return _timed(envelope, started)

    @mcp.tool(name="check_authority", title="Check signing authority", annotations=_READ_ONLY)
    def check_authority_tool(records: PackageRecords) -> Envelope:
        """Tool 4. Check that whoever approved the submittal and whoever authorized the
        release had authority on that date, for that action and that order value, under the
        project's authority matrix and any delegation in force."""
        started = time.perf_counter()
        policy = tools.policy(records.project_id)
        controlling = resolve_controlling_records(records, policy)
        result = check_authority(records, controlling, policy)
        envelope = authority_envelope(
            result, run_id=new_id(IdPrefix.RUN), synthetic_data=records.synthetic_data
        )
        return _timed(envelope, started)

    @mcp.tool(name="track_review_notes", title="Track review notes", annotations=_READ_ONLY)
    def track_review_notes_tool(records: PackageRecords) -> Envelope:
        """Tool 5. List the reviewer's notes on the reviewed submittal, decide under the
        project policy which ones block release, and whether each is closed by a later
        revision, a transmittal response or an email."""
        started = time.perf_counter()
        policy = tools.policy(records.project_id)
        controlling = resolve_controlling_records(records, policy)
        result = track_review_notes(records, controlling, policy)
        envelope = notes_envelope(
            result, policy, run_id=new_id(IdPrefix.RUN), synthetic_data=records.synthetic_data
        )
        return _timed(envelope, started)

    @mcp.tool(
        name="check_release_readiness",
        title="Decide release readiness",
        annotations=_READ_ONLY,
    )
    def check_release_readiness_tool(records: PackageRecords) -> Envelope:
        """Tool 6. A caller-supplied snapshot receives needs_human with a hand-off to
        assess_package. Pass the source files to assess_package for a grounded verdict
        under rules R1 to R10 and the project's release policy."""
        started = time.perf_counter()
        policy = tools.policy(records.project_id)
        try:
            envelope = unverified_readiness(records, policy)
        except ValueError as error:
            raise ToolError(f"The records cannot be decided: {error}") from error
        return _timed(envelope, started)

    # Schedule tools -------------------------------------------------------------------

    @mcp.tool(
        name="compute_release_window",
        title="Compute the release window",
        annotations=_READ_ONLY,
    )
    def compute_release_window_tool(
        records: PackageRecords,
        readiness: Annotated[
            Envelope | None,
            Field(
                description="The package's check_release_readiness envelope, when there is "
                "one. It says whether a resubmittal is still needed (which takes a review "
                "cycle off an approval-based window) and whether release is still gated by "
                "drawings.",
            ),
        ] = None,
    ) -> Envelope:
        """Tool 7. The latest date the package can be released to manufacture and still
        reach site by its required-on-site date: ROS less the site buffer, transit and the
        quoted lead time, on the factory and site calendars of the project policy.
        Returns the conservative (longest lead time) and optimistic (shortest) dates, the
        slack in days from records.as_of (negative when the window has closed), the
        schedule float and delay cost of the package, and every input with its source;
        policy defaults are labeled as assumptions. A quote whose clock basis or week type
        is missing or ambiguous gives needs_human with the question for the supplier."""
        policy = tools.policy(records.project_id)
        try:
            return compute_release_window(records, policy, readiness=readiness)
        except WindowInputError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="rank_release_priority",
        title="Rank packages by release priority",
        annotations=_READ_ONLY,
    )
    def rank_release_priority_tool(
        envelopes: Annotated[
            list[Envelope],
            Field(
                min_length=1,
                max_length=MAX_PRIORITY_ENVELOPES,
                description="check_release_readiness and compute_release_window envelopes "
                "of any packages and projects, at most one of each per package, exactly as "
                "they were returned.",
            ),
        ],
    ) -> Envelope:
        """Tool 8. Rank the portfolio by what to chase first: blocked packages whose
        window has closed, then blocked, needs_human, ready_partial and ready; within each,
        the least slack, then critical and low-float schedule activities, then the highest
        cost of delay, then project and package id. Each row gives the next action, the
        role that owns it, the date it is due to keep the window, and its evidence. A
        package with no readiness verdict is never ranked as ready."""
        try:
            return rank_release_priority(envelopes)
        except PriorityInputError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(
        name="estimate_lead_time",
        title="Lead-time ranges from past quotes",
        annotations=_READ_ONLY,
    )
    def estimate_lead_time_tool(
        records: Annotated[
            list[PackageRecords],
            Field(
                min_length=1,
                max_length=MAX_LEAD_TIME_RECORDS,
                description="Package records of any projects, exactly as ingest_documents "
                "returned them in result.records. Only their quotes are read.",
            ),
        ],
        as_of: Annotated[
            datetime,
            Field(description="Quotes dated after this moment are left out. With a time zone."),
        ],
        package_type: Annotated[
            PackageType | None,
            Field(description="Only this equipment type. Every type when omitted."),
        ] = None,
        target: Annotated[
            PackageRef | None,
            Field(
                description="A package among the records whose own quote is compared with "
                "the others and left out of the ranges.",
            ),
        ] = None,
    ) -> LeadTimeResult:
        """How long suppliers quote for each kind of equipment, from the quotes on file.
        Use it before a package has a quote, or to check a new quote against past ones.
        One quote counts per package, and quotes are pooled only when they share the
        equipment type, the event that starts the lead-time clock and the kind of week.
        Each range gives shortest, typical_low, typical_high, plan_for and longest; every
        one is a value a cited quote prints, never an average or a model's estimate. Fewer
        than five quotes on a basis give needs_human, no number and a hand-off, and a quote
        with no clear basis is listed in skipped. With target, a quote shorter than nine in
        ten past quotes gets a hand-off to the buyer. The release window always uses the
        package's own quote; this tool never replaces it."""
        request = LeadTimeRequest(
            records=records, as_of=as_of, package_type=package_type, target=target
        )
        try:
            return estimate_lead_time(request)
        except LeadTimeInputError as exc:
            raise ToolError(str(exc)) from exc

    # Drafts ---------------------------------------------------------------------------

    @mcp.tool(name="draft_actions", title="Draft requests and RFIs", annotations=_READ_ONLY)
    def draft_actions_tool(
        envelopes: Annotated[
            list[Envelope],
            Field(
                min_length=1,
                max_length=MAX_DRAFT_ENVELOPES,
                description="releasegate/1.0 envelopes from the package tools, all for "
                "the same project and package, exactly as they were returned.",
            ),
        ],
    ) -> Envelope:
        """Tool 9. Draft what one package's results call for: a request for resubmittal
        to the supplier for each failing configuration or disposition check, a request for
        approval or for information to each role a hand-off names. Use assess_package
        with the source files to obtain a release letter. Every point cites the
        findings and documents it comes from. Nothing is sent: each draft names the role
        that reviews, approves and sends it."""
        try:
            return draft_actions(DraftRequest(envelopes=envelopes))
        except DraftInputError as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool(name="calendar_events", title="Release calendar of due dates", annotations=_READ_ONLY)
    def calendar_events_tool(
        envelopes: Annotated[
            list[Envelope],
            Field(
                min_length=1,
                max_length=MAX_CALENDAR_ENVELOPES,
                description="releasegate/1.0 envelopes from any packages of a project, "
                "exactly as they were returned.",
            ),
        ],
    ) -> CalendarResult:
        """List the dates in a set of results, earliest first: each hand-off's due date
        for the role that must act (identical hand-offs merged), and each release window's
        latest safe and optimistic release dates with the days left or the days since it
        closed. Every event cites the evidence its date rests on, and windows that give no
        date are listed in skipped, never guessed. Use the REST route /v1/calendar/ics for
        the same events as an .ics file."""
        return calendar_events(CalendarRequest(envelopes=envelopes))

    if tools.settings.revision_comparison_enabled:

        @mcp.tool(
            name="compare_revisions",
            title="Compare two cited revision snapshots",
            annotations=_READ_ONLY,
        )
        def compare_revisions_tool(snapshots: tuple[Envelope, Envelope]) -> RevisionComparison:
            """Compare two resolve_controlling_records runs for the same package.

            Returns cited revision and attribute changes in chronological order. Missing or
            ambiguous records stay unknown and each run's original hand-offs are preserved.
            """
            try:
                return compare_revisions(RevisionComparisonRequest(snapshots=snapshots))
            except RevisionComparisonError as exc:
                raise ToolError(str(exc)) from exc

    if tools.settings.executive_brief_enabled:

        @mcp.tool(name="executive_brief", title="Weekly release briefing", annotations=_READ_ONLY)
        def executive_brief_tool(
            envelopes: Annotated[
                list[Envelope], Field(min_length=1, max_length=MAX_BRIEF_ENVELOPES)
            ],
        ) -> ExecutiveBrief:
            """Summarize existing readiness verdicts and optional release windows for a week.

            Every package names its original run and carries evidence and hand-offs.
            Provide readiness for every package. Missing release dates stay unknown.
            """
            try:
                return executive_brief(ExecutiveBriefRequest(envelopes=envelopes))
            except BriefInputError as exc:
                raise ToolError(str(exc)) from exc

    if tools.settings.release_evidence_enabled:

        @mcp.tool(
            name="release_evidence_packet",
            title="Index a verdict's evidence",
            annotations=_READ_ONLY,
        )
        def release_evidence_tool(
            verdict: Envelope,
            controlling_records: Envelope | None = None,
            newer_verdict: Envelope | None = None,
        ) -> ReleaseEvidencePacket:
            """Export the supplied readiness verdict and its citations by document and hash.

            Supply optional matching controlling records and a later verdict for the same package.
            The result records the submitted runs and their evidence without checking freshness
            against stored verdicts or rerunning the decision.
            """
            try:
                return release_evidence_packet(
                    ReleaseEvidenceRequest(
                        verdict=verdict,
                        controlling_records=controlling_records,
                        newer_verdict=newer_verdict,
                    )
                )
            except PacketInputError as exc:
                raise ToolError(str(exc)) from exc

    # Graph tools ----------------------------------------------------------------------

    @mcp.tool(title="Evidence graph overview", annotations=_READ_ONLY)
    def graph_overview() -> GraphOverview:
        """The projects in the evidence graph and its node and link counts, and whether
        the answer came from Neo4j or from the project folders."""
        return GraphOverview(
            source=tools.graph_source,
            projects=tools.ask_graph(tools.graph.projects),
            stats=tools.ask_graph(tools.graph.stats),
        )

    @mcp.tool(title="One project's evidence graph", annotations=_READ_ONLY)
    def graph_project(
        project: Annotated[str, Field(min_length=1, max_length=40, description="e.g. ALPHA")],
        package: Annotated[
            str | None, Field(max_length=60, description="e.g. SWGR-A, for one package only")
        ] = None,
    ) -> Graph:
        """Documents, packages, purchase orders and their links for one project, with the
        vendors and people linked to them."""
        found = tools.ask_graph(lambda: tools.graph.subgraph(project.strip().upper(), package))
        if not found.nodes:
            raise ToolError(f"No project {project!r} in the evidence graph.")
        return found

    @mcp.tool(title="What a record links to", annotations=_READ_ONLY)
    def graph_neighborhood(
        node_id: Annotated[
            str,
            Field(min_length=3, max_length=200, description="e.g. po:ALPHA/PO-ALPHA-1001"),
        ],
        depth: Annotated[int, Field(ge=1, le=2)] = 1,
        limit: Annotated[int, Field(ge=1, le=300)] = 150,
    ) -> Graph:
        """A node and what lies within one or two links of it: which documents revise a
        purchase order, who sent an email, what a vendor supplies. Use graph_search to
        find node ids."""
        found = tools.ask_graph(lambda: tools.graph.neighborhood(node_id, depth, limit))
        if not found.nodes:
            raise ToolError(f"No node {node_id!r} in the evidence graph.")
        return found

    @mcp.tool(title="Find records by name", annotations=_READ_ONLY)
    def graph_search(
        text: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
    ) -> list[GraphNode]:
        """Nodes whose name contains the text, case ignored: a PO number, a vendor, a
        person, a file name. Shortest names first."""
        return tools.ask_graph(lambda: tools.graph.search(text, limit))

    @mcp.tool(title="Vendor exposure across projects", annotations=_READ_ONLY)
    def graph_vendors() -> list[VendorExposure]:
        """Each vendor with the projects, packages, orders and revisions it appears on.
        Counts only; no predicted score."""
        return tools.ask_graph(tools.graph.vendors)

    @mcp.tool(title="Vendor delivery-risk scorecard", annotations=_READ_ONLY)
    def graph_vendor_scorecard() -> list[VendorScorecard]:
        """Each vendor's delivery-risk signals, read from its documents: purchase order
        revisions reissued after the first on file, revisions printed on hold or
        cancelled, revisions not executed, and the review comment and submittal documents
        filed under packages that only this vendor supplies. Every count lists the
        documents it rests on, with file, sha256 and the printed text where kept. There is
        no score or prediction; a zero means no such document is on file."""
        return tools.ask_graph(tools.graph.vendor_scorecard)

    @mcp.tool(title="People on project email", annotations=_READ_ONLY)
    def graph_people() -> list[PersonActivity]:
        """People on project email, busiest first, with what they sent and received and
        the projects and packages they touch."""
        return tools.ask_graph(tools.graph.people)

    return mcp


__all__ = [
    "INSTRUCTIONS",
    "MAX_FILE_BYTES",
    "MAX_INGEST_BYTES",
    "MAX_INGEST_FILES",
    "DocumentClassification",
    "GraphOverview",
    "PurchaseOrderReading",
    "ReleaseGateTools",
    "build_server",
]
