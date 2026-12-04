"""The scenario language: YAML files that describe a package's history.

A **package scenario** (``releasegate-scenario/1``) tells one long-lead package's story in
the order it happened: the purchase order and its revisions, each submittal revision with
its transmittal and review (stamp, disposition, comments), the supplier quote, email
threads, delegations, addenda, and the package's place in the schedule. A **project file**
(``releasegate-project/1``) holds what the packages share: the contract, the authority
matrix, the schedule calendars and the as-of date, and lists the package scenarios.

People are named by **party references** rather than by name, so a scenario stays valid
for any generated world: ``<side>.<role>[.<n>]``, where side is ``owner``, ``engineer``,
``contractor`` or ``vendor`` (the package's manufacturer), role is a :class:`Role` value,
and ``n`` picks the n-th person with that role (default 1). For example
``engineer.engineer_of_record.2`` is the project engineer's second EOR.

Every document a scenario produces may come in several **copies**: ``native`` (the clean
PDF), or a degraded copy such as ``flatbed-moderate``, ``fax-mild`` or ``photo-severe``.
Scenario files describe intent only. What a reader should find in each file is written
by the renderer as generator labels, in a folder apart from the documents.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal, Self, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from releasegate_core.enums import Disposition, PackageType, Role
from releasegate_synth.documents.authority import AuthorityAction, DelegationCase
from releasegate_synth.documents.po import POLayout, POStatus
from releasegate_synth.documents.quote import LeadTime, QuoteLayout
from releasegate_synth.documents.review_comments import CommentsLayout, ReviewNote
from releasegate_synth.documents.stamp import StampStyle
from releasegate_synth.documents.submittal import SubmittalLayout
from releasegate_synth.documents.transmittal import TransmittalLayout
from releasegate_synth.handwriting import Messiness

PACKAGE_SCHEMA = "releasegate-scenario/1"
PROJECT_SCHEMA = "releasegate-project/1"

PartyRef = Annotated[str, Field(pattern=r"^(owner|engineer|contractor|vendor)\.[a-z_]+(\.[1-9])?$")]
CopyName = Annotated[str, Field(pattern=r"^(native|(flatbed|fax|photo)-(mild|moderate|severe))$")]
Tag = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]*$")]
FileName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._()-]*\.[a-z]{2,4}$")]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _Document(_Spec):
    copies: Annotated[list[CopyName], Field(min_length=1)] = Field(
        default_factory=lambda: ["native"]
    )
    """Which copies of this document exist in the set."""
    file: FileName | None = None
    """File name of the native copy, when the default name is not wanted."""


# --- Package --------------------------------------------------------------------------


class ScheduleSpec(_Spec):
    """The package's chain in the master schedule (working days)."""

    ros_date: date
    lead_time_days: Annotated[int, Field(ge=1, le=1000)]
    submittal_days: Annotated[int, Field(ge=1)] = 15
    review_days: Annotated[int, Field(ge=1)] = 10
    transit_days: Annotated[int, Field(ge=1)] = 5
    install_days: Annotated[int, Field(ge=1)] = 10


class PackageSpec(_Spec):
    tag: Tag
    type: PackageType
    description: Annotated[str, Field(min_length=1)]
    """A short name, for example ``480V switchgear``."""
    title: str | None = None
    """Printed equipment title; defaults to the package type's standard title."""
    spec_section: Annotated[str, Field(pattern=r"^[0-9]{2} [0-9]{2} [0-9]{2}$")]
    submittal_number: Annotated[str, Field(pattern=r"^[0-9A-Z][0-9A-Z .-]*$")]
    vendor: Annotated[int, Field(ge=0)] = 0
    """Index into the world's manufacturers."""
    ofci: bool = False
    attributes: dict[str, str] = Field(default_factory=dict[str, str])
    """Changes to the package type's preset values, as the original PO prints them."""
    price: Annotated[Decimal, Field(gt=0)] = Decimal(1250000)
    currency: Literal["USD", "EUR", "INR"] = "USD"
    schedule: ScheduleSpec


class PORevisionSpec(_Document):
    issued: date
    description: Annotated[str, Field(min_length=1)]
    attributes: dict[str, str] = Field(default_factory=dict[str, str])
    """Attributes this revision sets."""
    remove: list[str] = Field(default_factory=list[str])
    """Attributes this revision deletes."""
    notes: list[str] = Field(default_factory=list[str])
    status: POStatus = POStatus.EXECUTED
    signed_on: date | None = None
    status_reason: str | None = None


class POSpec(_Document):
    number: Tag
    issued: date
    layout: POLayout = POLayout.A
    status: POStatus = POStatus.EXECUTED
    status_reason: str | None = None
    signer: PartyRef = "contractor.procurement_manager"
    buyer: PartyRef = "contractor.buyer"
    """The PO is issued by the buyer's organization: the owner on OFCI packages."""
    revisions: list[PORevisionSpec] = Field(default_factory=list[PORevisionSpec])

    @model_validator(mode="after")
    def _dated_in_order(self) -> Self:
        days = [self.issued, *(r.issued for r in self.revisions)]
        if days != sorted(days):
            raise ValueError("PO revisions must be in date order")
        return self


class StampSpec(_Spec):
    style: StampStyle = StampStyle.CHECKBOX
    wording: str | None = None
    ink: Literal["red", "blue", "green", "black"] = "red"
    rotation: Annotated[float, Field(ge=-10, le=10)] = 0
    revision: str | None = None
    """The revision the stamp names, when it differs from the submittal's (case 4)."""
    handwriting: Messiness | None = None


class ReviewSpec(_Document):
    """The reviewer's return: a stamped copy, a return transmittal and any comments."""

    reviewed_on: date
    disposition: Disposition
    reviewer: PartyRef = "engineer.engineer_of_record"
    stamp: StampSpec = StampSpec()
    notes: list[ReviewNote] = Field(default_factory=list[ReviewNote])
    comments_layout: CommentsLayout = CommentsLayout.A
    returned_on: date | None = None
    """Date on the return transmittal; defaults to the day after the review."""
    transmittal: Tag | None = None
    transmittal_layout: TransmittalLayout = TransmittalLayout.A

    @model_validator(mode="after")
    def _notes_fit_the_disposition(self) -> Self:
        if self.notes and self.disposition not in {
            Disposition.APPROVED_AS_NOTED,
            Disposition.REVISE_AND_RESUBMIT,
            Disposition.REJECTED,
        }:
            raise ValueError(f"a {self.disposition.value} review has no comments")
        if self.returned_on is not None and self.returned_on < self.reviewed_on:
            raise ValueError("a submittal cannot be returned before it is reviewed")
        return self


class SubmittalSpec(_Document):
    revision: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,3}$")]
    issued: date
    layout: SubmittalLayout = SubmittalLayout.A
    description: str = "Issued for review"
    attributes: dict[str, str] = Field(default_factory=dict[str, str])
    """Values that differ from the package's attributes on this revision."""
    remove: list[str] = Field(default_factory=list[str])
    deviations: list[str] = Field(default_factory=list[str])
    transmittal: Tag | None = None
    transmittal_layout: TransmittalLayout = TransmittalLayout.A
    review: ReviewSpec | None = None

    @model_validator(mode="after")
    def _reviewed_after_issue(self) -> Self:
        if self.review is not None and self.review.reviewed_on < self.issued:
            raise ValueError(f"Rev {self.revision} is reviewed before it was issued")
        return self


class QuoteSpec(_Document):
    number: Tag
    issued: date
    valid_until: date
    lead_time: LeadTime
    revision: Annotated[int, Field(ge=0)] = 0
    layout: QuoteLayout = QuoteLayout.A
    transit_days: Annotated[int, Field(ge=0, le=120)] | None = None
    incoterm: str = "FCA factory"
    factory_calendar_note: str | None = None
    notes: list[str] = Field(default_factory=list[str])
    contact: PartyRef = "vendor.supplier"
    customer: PartyRef = "contractor.buyer"
    """Who the quote is addressed to; the owner's buyer on owner-furnished packages."""


class _Message(_Spec):
    sent: datetime
    """Local time in the project's time zone, unless an offset is given."""
    sender: PartyRef
    to: Annotated[list[PartyRef], Field(min_length=1)]
    cc: list[PartyRef] = Field(default_factory=list[PartyRef])
    attachments: list[Slug] = Field(default_factory=list[Slug])
    """Ids of documents in this scenario to attach (native copies)."""
    variant: Annotated[int, Field(ge=0, le=2)] = 0


class NoteClosureMessage(_Message):
    kind: Literal["note_closure"]
    note: Annotated[int, Field(ge=1)]
    revision: str
    sheet: str
    closes: bool = True


class EarlyReleaseMessage(_Message):
    kind: Literal["early_release"]
    scope: Annotated[str, Field(min_length=1)]
    start: date
    end: date


class ReturnedOnMessage(_Message):
    kind: Literal["returned_on"]
    revision: str
    returned: date
    disposition: str


class ApprovalMessage(_Message):
    """The owner's representative approves a submittal revision in writing (OFCI)."""

    kind: Literal["approval"]
    revision: str


class FreeMessage(_Message):
    kind: Literal["message"]
    body: Annotated[str, Field(min_length=1)]


Message = Annotated[
    NoteClosureMessage | EarlyReleaseMessage | ReturnedOnMessage | ApprovalMessage | FreeMessage,
    Field(discriminator="kind"),
]


class ThreadSpec(_Spec):
    id: Slug
    subject: Annotated[str, Field(min_length=1)]
    messages: Annotated[list[Message], Field(min_length=1)]


class DelegationSpec(_Spec):
    reference: Tag
    role: Role
    delegator: PartyRef
    delegate: PartyRef
    case: DelegationCase
    act_date: date
    """The signature the delegation is tested against."""
    act_value: Annotated[Decimal, Field(gt=0)] | None = None
    """Defaults to the package price."""
    actions: list[AuthorityAction] = Field(
        default_factory=lambda: [AuthorityAction.APPROVE_SUBMITTAL]
    )
    format: Literal["pdf", "eml", "both"] = "pdf"
    copies: Annotated[list[CopyName], Field(min_length=1)] = Field(
        default_factory=lambda: ["native"]
    )


class AddendumSpec(_Document):
    number: Annotated[int, Field(ge=1)]
    issued: date
    attributes: Annotated[dict[str, str], Field(min_length=1)]
    narrative: str = ""
    signer: PartyRef = "engineer.engineer_of_record"


class DuplicateSpec(_Spec):
    """A second upload of a document under another name (case 12)."""

    of: Slug
    file: FileName


class PackageScenario(_Spec):
    schema_: Literal["releasegate-scenario/1"] = Field(alias="schema")
    id: Slug
    synthetic: Literal[True]
    project: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]*$")]
    description: Annotated[str, Field(min_length=1)]
    """What the scenario is for. Written to the labels, never to a document."""
    cases: list[Annotated[int, Field(ge=1, le=12)]] = Field(default_factory=list[int])
    """SPEC §18 adversarial cases the scenario exercises. Labels only."""
    seed: int = 0
    package: PackageSpec
    purchase_order: POSpec
    submittals: list[SubmittalSpec] = Field(default_factory=list[SubmittalSpec])
    quote: QuoteSpec | None = None
    threads: list[ThreadSpec] = Field(default_factory=list[ThreadSpec])
    delegations: list[DelegationSpec] = Field(default_factory=list[DelegationSpec])
    addenda: list[AddendumSpec] = Field(default_factory=list[AddendumSpec])
    duplicates: list[DuplicateSpec] = Field(default_factory=list[DuplicateSpec])

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        revisions = [s.revision for s in self.submittals]
        if len(set(revisions)) != len(revisions):
            raise ValueError("submittal revisions must be unique")
        issued = [s.issued for s in self.submittals]
        if issued != sorted(issued):
            raise ValueError("submittal revisions must be in date order")
        threads = [t.id for t in self.threads]
        if len(set(threads)) != len(threads):
            raise ValueError("thread ids must be unique")
        return self


# --- Project ----------------------------------------------------------------------------


class ContractSpec(_Spec):
    number: Tag
    effective: date
    title: str = "General Conditions (excerpt)"
    precedence_variant: Annotated[int, Field(ge=0, le=1)] = 0
    shop_drawing_variant: Annotated[int, Field(ge=0, le=1)] = 0
    deviation_variant: Annotated[int, Field(ge=0, le=1)] = 0
    early_release_allowed: bool = True
    early_release_variant: Annotated[int, Field(ge=0, le=1)] = 0
    early_release_authorizer: Role = Role.OWNER_REPRESENTATIVE
    shop_drawing_approver: Role = Role.ENGINEER_OF_RECORD


class AuthorityEntrySpec(_Spec):
    person: PartyRef
    package_types: list[PackageType] = Field(default_factory=lambda: list(PackageType))
    actions: Annotated[list[AuthorityAction], Field(min_length=1)]
    max_value: Annotated[Decimal, Field(gt=0)] | None = None
    effective_from: date
    effective_to: date | None = None


class AuthoritySpec(_Spec):
    issued: date
    revision: Annotated[int, Field(ge=0)] = 0
    issuer: Literal["owner", "contractor", "engineer"] = "owner"
    entries: Annotated[list[AuthorityEntrySpec], Field(min_length=1)]


class CalendarSpec(_Spec):
    name: Annotated[str, Field(min_length=1)]
    workdays: list[Annotated[int, Field(ge=0, le=6)]] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4]
    )
    holidays: list[date] = Field(default_factory=list[date])


class ProjectScheduleSpec(_Spec):
    calendar: CalendarSpec
    factory_calendar: CalendarSpec | None = None
    commissioning_days: Annotated[int, Field(ge=1)] = 10


class ProjectFile(_Spec):
    schema_: Literal["releasegate-project/1"] = Field(alias="schema")
    synthetic: Literal[True]
    project: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9]*$")]
    as_of: date
    """The schedule data date and the date the set is evaluated on."""
    timezone: str = "UTC"
    seed: int = 0
    contract: ContractSpec
    authority: AuthoritySpec
    schedule: ProjectScheduleSpec
    packages: Annotated[list[str], Field(min_length=1)]
    """Package scenario files, relative to this file."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


# --- Loading --------------------------------------------------------------------------


class ScenarioError(ValueError):
    pass


def _load_yaml(path: Path) -> dict[str, Any]:
    data: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ScenarioError(f"{path} is not a YAML mapping")
    return cast(dict[str, Any], data)


def load_package(path: Path) -> PackageScenario:
    data = _load_yaml(path)
    if data.get("schema") != PACKAGE_SCHEMA:
        raise ScenarioError(f"{path} is not a {PACKAGE_SCHEMA} file")
    return PackageScenario.model_validate(data)


def load_project(path: Path) -> tuple[ProjectFile, list[PackageScenario]]:
    data = _load_yaml(path)
    if data.get("schema") != PROJECT_SCHEMA:
        raise ScenarioError(f"{path} is not a {PROJECT_SCHEMA} file")
    project = ProjectFile.model_validate(data)
    packages = [load_package(path.parent / name) for name in project.packages]
    for package in packages:
        if package.project != project.project:
            raise ScenarioError(f"scenario {package.id} belongs to {package.project}")
    tags = [p.package.tag for p in packages]
    if len(set(tags)) != len(tags):
        raise ScenarioError("two scenarios describe the same package tag")
    ids = [p.id for p in packages]
    if len(set(ids)) != len(ids):
        raise ScenarioError("scenario ids must be unique within a project")
    return project, packages
