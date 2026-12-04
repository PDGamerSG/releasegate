"""Turn a project file and its package scenarios into a document set with labels.

The renderer builds every document with the existing generators, makes the degraded
copies each scenario asks for, and records a generator label for every file. Paths are
relative to the documents root: ``<PROJECT>/project/...`` for shared documents and
``<PROJECT>/<TAG>/...`` for each package. Writing the set to disk, with the labels in a
separate folder, is :mod:`releasegate_synth.scenario.output`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Literal
from zoneinfo import ZoneInfo

from releasegate_core.enums import DocType, PackageType, Role
from releasegate_synth.documents.authority import (
    AuthorityEntry,
    AuthorityMatrix,
    delegation_for_case,
    render_authority_xlsx,
    render_delegation_eml,
    render_delegation_pdf,
)
from releasegate_synth.documents.contract import (
    Addendum,
    ContractExcerpt,
    deviation_clause,
    early_release_clause,
    precedence_clause,
    render_addendum_pdf,
    render_contract_pdf,
    shop_drawing_clause,
)
from releasegate_synth.documents.emails import ThreadMessage, build_thread
from releasegate_synth.documents.msp import render_msp_xml
from releasegate_synth.documents.office import Attachment, render_eml
from releasegate_synth.documents.pd_log import PackageDetails, render_pd_log
from releasegate_synth.documents.po import (
    AttributeValue,
    POLine,
    POStatus,
    PurchaseOrder,
    RevisionEntry,
)
from releasegate_synth.documents.po_render import render_po
from releasegate_synth.documents.po_series import RevisionChange, revision_series
from releasegate_synth.documents.quote import Quote, render_quote
from releasegate_synth.documents.review_comments import ReviewComments, render_review_comments
from releasegate_synth.documents.scenario_emails import (
    EarlyReleaseEmail,
    NoteClosureEmail,
    OwnerApprovalEmail,
    ReturnedOnEmail,
)
from releasegate_synth.documents.stamp import ReviewStamp
from releasegate_synth.documents.submittal import Sheet, Submittal, SubmittalRevisionEntry
from releasegate_synth.documents.submittal_render import render_submittal
from releasegate_synth.documents.transmittal import (
    Transmittal,
    TransmittalItem,
    TransmittalPurpose,
    render_transmittal,
)
from releasegate_synth.documents.xer import render_xer
from releasegate_synth.presets import PACKAGE_TITLES, preset
from releasegate_synth.registry import (
    SyntheticOrganization,
    SyntheticPerson,
    SyntheticProject,
    World,
)
from releasegate_synth.scans import ScanKind, Severity, photograph, scan_pdf
from releasegate_synth.scenario.labels import DocumentLabel, ScenarioLabels, SetLabels
from releasegate_synth.scenario.model import (
    ApprovalMessage,
    EarlyReleaseMessage,
    Message,
    NoteClosureMessage,
    PackageScenario,
    ProjectFile,
    ReturnedOnMessage,
    ScenarioError,
    SubmittalSpec,
)
from releasegate_synth.schedule import PackagePlan, Schedule, ScheduleCalendar, package_schedule

PRECEDENCE = [DocType.CONTRACT, DocType.ADDENDUM, DocType.PURCHASE_ORDER, DocType.SUBMITTAL]
WITNESS_TEST_PRICE = Decimal(18500)
COPY_SUFFIX = {"flatbed": "_scanned", "fax": "_fax", "photo": "_photo"}
SEVERITIES = {"mild": Severity.MILD, "moderate": Severity.MODERATE, "severe": Severity.SEVERE}
MediaType = Literal["application/pdf", "image/jpeg", "application/octet-stream"]


@dataclass(frozen=True)
class RenderedFile:
    path: str
    content: bytes
    label: DocumentLabel


@dataclass
class RenderedSet:
    project: str
    labels: SetLabels
    files: list[RenderedFile]

    def file(self, path: str) -> RenderedFile:
        for rendered in self.files:
            if rendered.path == path:
                return rendered
        raise KeyError(path)


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def derived_seed(*parts: object) -> int:
    digest = hashlib.sha256(":".join(str(p) for p in parts).encode()).hexdigest()
    return int(digest[:8], 16)


def _media_type(path: str) -> MediaType:
    suffix = PurePosixPath(path).suffix
    if suffix == ".pdf":
        return "application/pdf"
    if suffix == ".jpg":
        return "image/jpeg"
    return "application/octet-stream"


@dataclass
class _Parties:
    world: World
    project: SyntheticProject
    vendor: SyntheticOrganization | None = None

    def organization(self, side: str) -> SyntheticOrganization:
        if side == "vendor":
            if self.vendor is None:
                raise ScenarioError("vendor references need a package")
            return self.vendor
        org_id = {
            "owner": self.project.owner_id,
            "engineer": self.project.engineer_id,
            "contractor": self.project.contractor_id,
        }[side]
        return self.world.organization(org_id)

    def person(self, ref: str) -> SyntheticPerson:
        side, role_name, *rest = ref.split(".")
        try:
            role = Role(role_name)
        except ValueError as exc:
            raise ScenarioError(f"{ref}: {role_name} is not a role") from exc
        number = int(rest[0]) if rest else 1
        people = self.world.people_at(self.organization(side).id, role)
        if len(people) < number:
            raise ScenarioError(f"{ref}: the world has {len(people)} {role_name} at {side}")
        return people[number - 1]


@dataclass(frozen=True)
class _Native:
    path: str
    content: bytes
    doc_type: DocType
    facts: dict[str, str]


@dataclass
class _Collector:
    """Accumulates rendered files and their labels for one folder of the set."""

    folder: str
    package_tag: str | None
    seed: int
    files: list[RenderedFile] = field(default_factory=list[RenderedFile])
    natives: dict[str, _Native] = field(default_factory=dict[str, _Native])

    def _add(self, name: str, content: bytes, label: dict[str, object]) -> RenderedFile:
        path = f"{self.folder}/{name}"
        if any(f.path == path for f in self.files):
            raise ScenarioError(f"two documents would be written to {path}")
        rendered = RenderedFile(
            path=path,
            content=content,
            label=DocumentLabel.model_validate({"path": path, "sha256": sha256(content), **label}),
        )
        self.files.append(rendered)
        return rendered

    def add(
        self,
        doc_id: str,
        doc_type: DocType,
        name: str,
        content: bytes,
        facts: dict[str, str],
        copies: list[str] | None = None,
    ) -> None:
        if doc_id in self.natives:
            raise ScenarioError(f"document id {doc_id} is used twice")
        copies = copies or ["native"]
        stem = PurePosixPath(name).stem
        base: dict[str, object] = {
            "doc_id": doc_id,
            "doc_type": doc_type,
            "package_tag": self.package_tag,
            "facts": facts,
        }
        if "native" in copies:
            self._add(name, content, base)
        self.natives[doc_id] = _Native(f"{self.folder}/{name}", content, doc_type, facts)
        for copy_kind in copies:
            if copy_kind == "native":
                continue
            if not name.endswith(".pdf"):
                raise ScenarioError(f"only PDF documents can be scanned or photographed: {name}")
            kind, severity_name = copy_kind.split("-")
            severity = SEVERITIES[severity_name]
            seed = derived_seed(self.seed, doc_id, copy_kind)
            if kind == "photo":
                degraded, scan = photograph(content, severity, seed)
                copy_name = f"{stem}{COPY_SUFFIX[kind]}.jpg"
            else:
                degraded, scan = scan_pdf(content, ScanKind(kind), severity, seed)
                copy_name = f"{stem}{COPY_SUFFIX[kind]}.pdf"
            self._add(
                copy_name,
                degraded,
                {
                    **base,
                    "copy_kind": copy_kind,
                    "expected_reading": scan.expected,
                    "generator": {"seed": seed, "pages": scan.pages, **scan.params},
                },
            )

    def duplicate(self, of: str, name: str) -> None:
        original = self.natives.get(of)
        if original is None:
            raise ScenarioError(f"duplicate of unknown document {of}")
        self._add(
            name,
            original.content,
            {
                "doc_id": of,
                "doc_type": original.doc_type,
                "package_tag": self.package_tag,
                "duplicate_of": original.path,
                "facts": original.facts,
            },
        )

    def labels(self) -> list[DocumentLabel]:
        return [f.label for f in self.files]


def _attribute_facts(values: list[AttributeValue]) -> dict[str, str]:
    return {f"attribute.{v.key}": v.value for v in values}


def _local(moment: datetime, zone: str) -> datetime:
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=ZoneInfo(zone))


class _PackageRenderer:
    def __init__(self, world: World, project_file: ProjectFile, scenario: PackageScenario):
        self.world = world
        self.project_file = project_file
        self.scenario = scenario
        self.package = scenario.package
        self.project = world.project(project_file.project)
        manufacturers = world.manufacturers()
        if self.package.vendor >= len(manufacturers):
            raise ScenarioError(f"the world has only {len(manufacturers)} manufacturers")
        self.vendor = manufacturers[self.package.vendor]
        self.parties = _Parties(world, self.project, self.vendor)
        self.out = _Collector(
            f"{self.project.code}/{self.package.tag}",
            self.package.tag,
            derived_seed(project_file.seed, scenario.seed, scenario.id),
        )
        self.title = self.package.title or PACKAGE_TITLES[self.package.type]
        values = dict(preset(self.package.type))
        values.update(self.package.attributes)
        self.baseline = values
        self.contractor = self.parties.organization("contractor")
        self.engineer = self.parties.organization("engineer")

    # -- purchase order ---------------------------------------------------------------

    def _lines(self) -> list[POLine]:
        return [
            POLine(
                line=1, description=self.title, quantity=Decimal(1), unit_price=self.package.price
            ),
            POLine(
                line=2,
                description="Factory witness testing",
                quantity=Decimal(1),
                unit="LS",
                unit_price=WITNESS_TEST_PRICE,
            ),
        ]

    def purchase_orders(self) -> None:
        spec = self.scenario.purchase_order
        signed = spec.status is not POStatus.UNSIGNED
        signer = self.parties.person(spec.signer)
        buyer = self.parties.person(spec.buyer)
        original = PurchaseOrder(
            po_number=spec.number,
            revision=0,
            issued=spec.issued,
            project_code=self.project.code,
            project_name=self.project.name,
            site=self.project.site,
            buyer_org=self.world.organization(buyer.organization_id),
            buyer=buyer,
            vendor=self.vendor,
            vendor_contact=self.parties.person("vendor.supplier"),
            package_tag=self.package.tag,
            package_type=self.package.type,
            package_title=self.title,
            ofci=self.package.ofci,
            lines=self._lines(),
            attributes=[AttributeValue(key=k, value=v) for k, v in self.baseline.items()],
            status=spec.status,
            history=[
                RevisionEntry(
                    revision=0, issued=spec.issued, description="Original issue", status=spec.status
                )
            ],
            signed_by=signer if signed else None,
            signed_on=spec.issued if signed else None,
            status_reason=spec.status_reason,
            required_on_site=self.package.schedule.ros_date,
            currency=self.package.currency,
        )
        changes = [
            RevisionChange(
                issued=r.issued,
                description=r.description,
                set_attributes=r.attributes,
                remove_attributes=frozenset(r.remove),
                notes=tuple(r.notes),
                status=r.status,
                signed_on=r.signed_on,
                status_reason=r.status_reason,
            )
            for r in spec.revisions
        ]
        copies = [spec.copies, *(r.copies for r in spec.revisions)]
        files = [spec.file, *(r.file for r in spec.revisions)]
        for order, order_copies, name in zip(
            revision_series(original, changes, signer), copies, files, strict=True
        ):
            self.out.add(
                f"po-rev{order.revision}",
                DocType.PURCHASE_ORDER,
                name or f"{order.po_number}_rev{order.revision}.pdf",
                render_po(order, spec.layout),
                {
                    "po_number": order.po_number,
                    "revision": str(order.revision),
                    "issued": order.issued.isoformat(),
                    "status": order.status.value,
                    "signed_on": order.signed_on.isoformat() if order.signed_on else "",
                    **_attribute_facts(order.attributes),
                },
                order_copies,
            )

    # -- submittals -------------------------------------------------------------------

    def _submittal(self, spec: SubmittalSpec, history: list[SubmittalRevisionEntry]) -> Submittal:
        values = dict(self.baseline)
        values.update(spec.attributes)
        for key in spec.remove:
            values.pop(key, None)
        attributes = [AttributeValue(key=k, value=v) for k, v in values.items()]
        half = len(attributes) // 2
        return Submittal(
            number=self.package.submittal_number,
            revision=spec.revision,
            issued=spec.issued,
            project_code=self.project.code,
            project_name=self.project.name,
            site=self.project.site,
            contractor=self.contractor,
            vendor=self.vendor,
            vendor_contact=self.parties.person("vendor.supplier"),
            package_tag=self.package.tag,
            package_type=self.package.type,
            package_title=self.title,
            po_number=self.scenario.purchase_order.number,
            spec_section=self.package.spec_section,
            sheets=[
                Sheet(
                    number="E-101", title="Ratings and general data", attributes=attributes[:half]
                ),
                Sheet(
                    number="E-102",
                    title="Construction and options",
                    attributes=attributes[half:],
                    notes=("All dimensions are in millimetres.",),
                ),
            ],
            deviations=tuple(spec.deviations),
            history=history,
        )

    def submittals(self) -> None:
        history: list[SubmittalRevisionEntry] = []
        number = self.package.submittal_number
        compact = number.replace(" ", "")
        for spec in self.scenario.submittals:
            rev = spec.revision.lower()
            history.append(
                SubmittalRevisionEntry(
                    revision=spec.revision, issued=spec.issued, description=spec.description
                )
            )
            submittal = self._submittal(spec, list(history))
            review = spec.review
            reviewer = self.parties.person(
                review.reviewer if review else "engineer.engineer_of_record"
            )
            description = f"{self.package.tag} {self.title} shop drawings"
            outgoing = Transmittal(
                number=spec.transmittal or f"TR-{self.package.tag}-{spec.revision}",
                sent=spec.issued,
                project_code=self.project.code,
                project_name=self.project.name,
                sender_org=self.contractor,
                sender=self.parties.person("contractor.document_controller"),
                recipient_org=self.engineer,
                recipient=reviewer,
                purpose=TransmittalPurpose.FOR_APPROVAL,
                items=[
                    TransmittalItem(
                        reference=number, revision=spec.revision, description=description
                    )
                ],
                copies_to=(self.parties.person("contractor.project_engineer"),),
            )
            self.out.add(
                f"transmittal-{rev}",
                DocType.TRANSMITTAL,
                f"{outgoing.number}.pdf",
                render_transmittal(outgoing, spec.transmittal_layout),
                {
                    "number": outgoing.number,
                    "sent": outgoing.sent.isoformat(),
                    "purpose": outgoing.purpose.value,
                    "submittal_number": number,
                    "revision": spec.revision,
                },
            )
            facts = {
                "submittal_number": number,
                "revision": spec.revision,
                "issued": spec.issued.isoformat(),
                "po_number": self.scenario.purchase_order.number,
                **_attribute_facts(submittal.attributes),
            }
            if review is None:
                self.out.add(
                    f"submittal-{rev}",
                    DocType.SUBMITTAL,
                    spec.file or f"{compact}_Rev{spec.revision}.pdf",
                    render_submittal(submittal, spec.layout),
                    facts,
                    spec.copies,
                )
                continue
            stamp = ReviewStamp(
                organization=self.engineer,
                reviewer=reviewer,
                reviewed_on=review.reviewed_on,
                disposition=review.disposition,
                wording=review.stamp.wording,
                submittal_number=number,
                revision=review.stamp.revision or spec.revision,
                style=review.stamp.style,
                ink=review.stamp.ink,
                rotation=review.stamp.rotation,
                comments_attached=bool(review.notes),
                handwriting=review.stamp.handwriting,
                handwriting_seed=derived_seed(self.out.seed, "stamp", spec.revision),
            )
            self.out.add(
                f"submittal-{rev}",
                DocType.SUBMITTAL,
                spec.file or f"{compact}_Rev{spec.revision}_reviewed.pdf",
                render_submittal(submittal, spec.layout, stamp),
                {
                    **facts,
                    "disposition": review.disposition.value,
                    "stamp_wording": stamp.printed_wording,
                    "stamp_revision": stamp.revision,
                    "reviewer": reviewer.name,
                    "reviewed_on": review.reviewed_on.isoformat(),
                    "stamp_handwritten": "yes" if review.stamp.handwriting else "no",
                },
                review.copies,
            )
            returned_on = review.returned_on or review.reviewed_on + timedelta(days=1)
            back = Transmittal(
                number=review.transmittal or f"RT-{self.package.tag}-{spec.revision}",
                sent=returned_on,
                project_code=self.project.code,
                project_name=self.project.name,
                sender_org=self.engineer,
                sender=reviewer,
                recipient_org=self.contractor,
                recipient=self.parties.person("contractor.document_controller"),
                purpose=TransmittalPurpose.REVIEWED,
                items=[
                    TransmittalItem(
                        reference=number,
                        revision=spec.revision,
                        description=description,
                        action=stamp.printed_wording,
                    )
                ],
                remarks=("Review comments attached.",) if review.notes else (),
            )
            self.out.add(
                f"return-{rev}",
                DocType.TRANSMITTAL,
                f"{back.number}.pdf",
                render_transmittal(back, review.transmittal_layout),
                {
                    "number": back.number,
                    "sent": returned_on.isoformat(),
                    "purpose": back.purpose.value,
                    "submittal_number": number,
                    "revision": spec.revision,
                    "action": stamp.printed_wording,
                },
            )
            if review.notes:
                comments = ReviewComments(
                    project_code=self.project.code,
                    project_name=self.project.name,
                    organization=self.engineer,
                    reviewer=reviewer,
                    reviewed_on=review.reviewed_on,
                    submittal_number=number,
                    revision=spec.revision,
                    package_tag=self.package.tag,
                    disposition=review.disposition,
                    notes=review.notes,
                )
                note_facts: dict[str, str] = {
                    "submittal_number": number,
                    "revision": spec.revision,
                }
                for note in review.notes:
                    note_facts[f"note.{note.number}.category"] = note.category
                    note_facts[f"note.{note.number}.text"] = note.text
                    note_facts[f"note.{note.number}.sheet"] = note.sheet or ""
                self.out.add(
                    f"comments-{rev}",
                    DocType.REVIEW_COMMENTS,
                    f"{compact}_Rev{spec.revision}_comments.pdf",
                    render_review_comments(comments, review.comments_layout),
                    note_facts,
                )

    # -- quote, delegations, addenda --------------------------------------------------

    def quote(self) -> None:
        spec = self.scenario.quote
        if spec is None:
            return
        customer = self.parties.person(spec.customer)
        quote = Quote(
            number=spec.number,
            revision=spec.revision,
            issued=spec.issued,
            valid_until=spec.valid_until,
            vendor=self.vendor,
            vendor_contact=self.parties.person(spec.contact),
            customer=self.world.organization(customer.organization_id),
            customer_contact=customer,
            project_name=self.project.name,
            package_tag=self.package.tag,
            package_type=self.package.type,
            package_title=self.title,
            lines=self._lines(),
            lead_time=spec.lead_time,
            transit_days=spec.transit_days,
            incoterm=spec.incoterm,
            factory_calendar_note=spec.factory_calendar_note,
            notes=tuple(spec.notes),
            currency=self.package.currency,
        )
        lead = spec.lead_time
        self.out.add(
            "quote",
            DocType.QUOTE,
            spec.file or f"{spec.number}.pdf",
            render_quote(quote, spec.layout),
            {
                "number": spec.number,
                "issued": spec.issued.isoformat(),
                "valid_until": spec.valid_until.isoformat(),
                "lead_time_min_weeks": str(lead.min_weeks),
                "lead_time_max_weeks": str(lead.max_weeks),
                "lead_time_basis": lead.basis.value,
                "week_type": lead.week_type.value,
                "lead_time_text": lead.text(),
                "transit_days": "" if spec.transit_days is None else str(spec.transit_days),
            },
            spec.copies,
        )

    def delegations(self) -> None:
        for spec in self.scenario.delegations:
            delegator = self.parties.person(spec.delegator)
            delegation = delegation_for_case(
                spec.case,
                reference=spec.reference,
                project_code=self.project.code,
                project_name=self.project.name,
                organization=self.world.organization(delegator.organization_id),
                delegator=delegator,
                delegate=self.parties.person(spec.delegate),
                role=spec.role,
                act_date=spec.act_date,
                act_package_type=self.package.type,
                act_value=spec.act_value or self.package.price,
                actions=tuple(spec.actions),
            )
            facts = {
                "reference": delegation.reference,
                "delegator": delegation.delegator.name,
                "delegate": delegation.delegate.name,
                "role": delegation.role.value,
                "valid_from": delegation.valid_from.isoformat(),
                "valid_to": delegation.valid_to.isoformat(),
                "package_types": ",".join(t.value for t in delegation.package_types),
                "max_value": "" if delegation.max_value is None else str(delegation.max_value),
            }
            slug = spec.reference.lower()
            if spec.format in ("pdf", "both"):
                self.out.add(
                    f"delegation-{slug}",
                    DocType.DELEGATION,
                    f"{spec.reference}.pdf",
                    render_delegation_pdf(delegation),
                    facts,
                    spec.copies,
                )
            if spec.format in ("eml", "both"):
                recipients = (self.parties.person("contractor.document_controller"),)
                self.out.add(
                    f"delegation-{slug}-email",
                    DocType.DELEGATION,
                    f"{spec.reference}.eml",
                    render_delegation_eml(delegation, recipients, self.project_file.timezone),
                    facts,
                )

    def addenda(self) -> None:
        for spec in self.scenario.addenda:
            signer = self.parties.person(spec.signer)
            addendum = Addendum(
                number=spec.number,
                contract_number=self.project_file.contract.number,
                project_name=self.project.name,
                issued=spec.issued,
                issuer=self.world.organization(signer.organization_id),
                signed_by=signer,
                package_tag=self.package.tag,
                package_type=self.package.type,
                changes=[AttributeValue(key=k, value=v) for k, v in spec.attributes.items()],
                narrative=spec.narrative,
            )
            self.out.add(
                f"addendum-{spec.number}",
                DocType.ADDENDUM,
                spec.file or f"Addendum_{spec.number:02d}_{self.package.tag}.pdf",
                render_addendum_pdf(addendum),
                {
                    "number": str(spec.number),
                    "issued": spec.issued.isoformat(),
                    "contract_number": addendum.contract_number,
                    **_attribute_facts(addendum.changes),
                },
                spec.copies,
            )

    # -- email threads ----------------------------------------------------------------

    def _message(self, spec: Message) -> tuple[ThreadMessage, dict[str, str]]:
        sender = self.parties.person(spec.sender)
        to = tuple(self.parties.person(p) for p in spec.to)
        cc = tuple(self.parties.person(p) for p in spec.cc)
        sent = _local(spec.sent, self.project_file.timezone)
        variant = spec.variant
        number = self.package.submittal_number
        facts: dict[str, str] = {"kind": spec.kind}
        if isinstance(spec, NoteClosureMessage):
            message = NoteClosureEmail(
                sender=sender,
                to=to,
                cc=cc,
                sent=sent,
                variant=variant,
                note=spec.note,
                submittal=number,
                revision=spec.revision,
                sheet=spec.sheet,
                closes=spec.closes,
            ).message()
            facts |= {
                "note": str(spec.note),
                "revision": spec.revision,
                "closes": "yes" if spec.closes else "no",
            }
        elif isinstance(spec, EarlyReleaseMessage):
            message = EarlyReleaseEmail(
                sender=sender,
                to=to,
                cc=cc,
                sent=sent,
                variant=variant,
                tag=self.package.tag,
                scope=spec.scope,
                start=spec.start,
                end=spec.end,
            ).message()
            facts |= {
                "scope": spec.scope,
                "start": spec.start.isoformat(),
                "end": spec.end.isoformat(),
            }
        elif isinstance(spec, ReturnedOnMessage):
            message = ReturnedOnEmail(
                sender=sender,
                to=to,
                cc=cc,
                sent=sent,
                variant=variant,
                submittal=number,
                revision=spec.revision,
                returned=spec.returned,
                disposition=spec.disposition,
            ).message()
            facts |= {"revision": spec.revision, "returned": spec.returned.isoformat()}
        elif isinstance(spec, ApprovalMessage):
            message = OwnerApprovalEmail(
                sender=sender,
                to=to,
                cc=cc,
                sent=sent,
                variant=variant,
                tag=self.package.tag,
                submittal=number,
                revision=spec.revision,
            ).message()
            facts |= {"revision": spec.revision, "approves": number}
        else:
            message = ThreadMessage(
                sender=sender,
                to=to,
                cc=cc,
                sent=sent,
                body=f"{spec.body}\n\nRegards,\n{sender.name}\n{sender.title}",
            )
        attachments: list[Attachment] = []
        for doc_id in spec.attachments:
            native = self.out.natives.get(doc_id)
            if native is None:
                raise ScenarioError(f"attachment {doc_id} is not a document in this scenario")
            name = PurePosixPath(native.path).name
            attachments.append(
                Attachment(filename=name, content=native.content, mime_type=_media_type(name))
            )
        facts["sent"] = message.sent.isoformat()
        facts["sender"] = message.sender.name
        if attachments:
            facts["attachments"] = ",".join(a.filename for a in attachments)
        return message.model_copy(update={"attachments": tuple(attachments)}), facts

    def threads(self) -> None:
        for thread in self.scenario.threads:
            built = [self._message(m) for m in thread.messages]
            specs = build_thread(
                f"{self.scenario.id}-{thread.id}", thread.subject, [m for m, _ in built]
            )
            for index, (spec, (_, facts)) in enumerate(zip(specs, built, strict=True), start=1):
                doc_type = (
                    DocType.EARLY_RELEASE if facts["kind"] == "early_release" else DocType.EMAIL
                )
                self.out.add(
                    f"{thread.id}-{index}",
                    doc_type,
                    f"{thread.id}-{index}.eml",
                    render_eml(spec),
                    {**facts, "subject": spec.subject, "thread": thread.id},
                )

    def render(self) -> tuple[ScenarioLabels, list[RenderedFile], PackagePlan, PackageDetails]:
        self.purchase_orders()
        self.submittals()
        self.quote()
        self.delegations()
        self.addenda()
        self.threads()
        for duplicate in self.scenario.duplicates:
            self.out.duplicate(duplicate.of, duplicate.file)
        schedule = self.package.schedule
        plan = PackagePlan(
            tag=self.package.tag,
            description=self.package.description,
            ros_date=schedule.ros_date,
            lead_time_days=schedule.lead_time_days,
            submittal_days=schedule.submittal_days,
            review_days=schedule.review_days,
            transit_days=schedule.transit_days,
            install_days=schedule.install_days,
        )
        details = PackageDetails(
            spec_section=self.package.spec_section,
            supplier=self.vendor.name,
            po_number=self.scenario.purchase_order.number,
            submittal_number=self.package.submittal_number,
        )
        labels = ScenarioLabels(
            scenario_id=self.scenario.id,
            package_tag=self.package.tag,
            description=" ".join(self.scenario.description.split()),
            cases=self.scenario.cases,
            documents=self.out.labels(),
        )
        return labels, self.out.files, plan, details


# --- Project ------------------------------------------------------------------------


def _calendar(id_: str, name: str, workdays: list[int], holidays: list[date]) -> ScheduleCalendar:
    return ScheduleCalendar(
        id=id_, name=name, workdays=frozenset(workdays), holidays=frozenset(holidays)
    )


def project_schedule(world: World, project_file: ProjectFile, plans: list[PackagePlan]) -> Schedule:
    project = world.project(project_file.project)
    spec = project_file.schedule
    others: tuple[ScheduleCalendar, ...] = ()
    if spec.factory_calendar is not None:
        factory = spec.factory_calendar
        others = (_calendar("2", factory.name, factory.workdays, factory.holidays),)
    return package_schedule(
        project_code=project.code,
        project_name=project.name,
        data_date=project_file.as_of,
        calendar=_calendar("1", spec.calendar.name, spec.calendar.workdays, spec.calendar.holidays),
        packages=plans,
        commissioning_days=spec.commissioning_days,
        other_calendars=others,
    )


def _project_documents(
    world: World,
    project_file: ProjectFile,
    plans: list[PackagePlan],
    details: dict[str, PackageDetails],
) -> list[RenderedFile]:
    project = world.project(project_file.project)
    parties = _Parties(world, project)
    out = _Collector(f"{project.code}/project", None, derived_seed(project_file.seed, "project"))
    contract = project_file.contract
    excerpt = ContractExcerpt(
        contract_number=contract.number,
        title=contract.title,
        project_code=project.code,
        project_name=project.name,
        owner=parties.organization("owner"),
        contractor=parties.organization("contractor"),
        effective=contract.effective,
        clauses=[
            precedence_clause(PRECEDENCE, "4.2", contract.precedence_variant),
            shop_drawing_clause(
                "5.1", contract.shop_drawing_approver, contract.shop_drawing_variant
            ),
            deviation_clause("5.2", contract.deviation_variant),
            early_release_clause(
                "5.3",
                contract.early_release_allowed,
                contract.early_release_authorizer,
                contract.early_release_variant,
            ),
        ],
    )
    out.add(
        "contract",
        DocType.CONTRACT,
        f"{contract.number}_excerpt.pdf",
        render_contract_pdf(excerpt),
        {
            "contract_number": contract.number,
            "effective": contract.effective.isoformat(),
            "early_release_allowed": "yes" if contract.early_release_allowed else "no",
            "shop_drawing_approver": contract.shop_drawing_approver.value,
        },
    )
    authority = project_file.authority
    entries: list[AuthorityEntry] = []
    for entry in authority.entries:
        person = parties.person(entry.person)
        entries.append(
            AuthorityEntry(
                person=person,
                role=person.role,
                package_types=tuple(entry.package_types) or tuple(PackageType),
                actions=tuple(entry.actions),
                max_value=entry.max_value,
                effective_from=entry.effective_from,
                effective_to=entry.effective_to,
            )
        )
    matrix = AuthorityMatrix(
        project_code=project.code,
        project_name=project.name,
        organization=parties.organization(authority.issuer),
        issued=authority.issued,
        revision=authority.revision,
        entries=entries,
    )
    out.add(
        "authority-matrix",
        DocType.AUTHORITY_MATRIX,
        f"{project.code}_authority_matrix_rev{authority.revision}.xlsx",
        render_authority_xlsx(matrix),
        {"issued": authority.issued.isoformat(), "entries": str(len(entries))},
    )
    schedule = project_schedule(world, project_file, plans)
    schedule_facts = {
        "data_date": project_file.as_of.isoformat(),
        "activities": str(len(schedule.activities)),
        **{f"ros.{p.tag}": p.ros_date.isoformat() for p in plans},
    }
    renderers: list[tuple[str, DocType, str, Callable[[], bytes]]] = [
        (
            "schedule-xer",
            DocType.SCHEDULE,
            f"{project.code}_schedule.xer",
            lambda: render_xer(schedule),
        ),
        (
            "schedule-xml",
            DocType.SCHEDULE,
            f"{project.code}_schedule.xml",
            lambda: render_msp_xml(schedule),
        ),
        (
            "pd-log",
            DocType.PD_LOG,
            f"{project.code}_PD_log.xlsx",
            lambda: render_pd_log(schedule, details),
        ),
    ]
    for doc_id, doc_type, name, render in renderers:
        out.add(doc_id, doc_type, name, render(), schedule_facts)
    return out.files


def render_project(
    world: World, project_file: ProjectFile, scenarios: list[PackageScenario]
) -> RenderedSet:
    """Render every package scenario and the project's shared documents."""
    files: list[RenderedFile] = []
    scenario_labels: list[ScenarioLabels] = []
    plans: list[PackagePlan] = []
    details: dict[str, PackageDetails] = {}
    for scenario in scenarios:
        if scenario.project != project_file.project:
            raise ScenarioError(f"scenario {scenario.id} belongs to {scenario.project}")
        labels, package_files, plan, detail = _PackageRenderer(
            world, project_file, scenario
        ).render()
        scenario_labels.append(labels)
        files.extend(package_files)
        plans.append(plan)
        details[plan.tag] = detail
    project_files = _project_documents(world, project_file, plans, details)
    labels = SetLabels(
        project=project_file.project,
        as_of=project_file.as_of,
        project_documents=[f.label for f in project_files],
        scenarios=scenario_labels,
    )
    return RenderedSet(project=project_file.project, labels=labels, files=[*project_files, *files])
