"""R10: every prerequisite the other rules depend on has a source (SPEC §6).

R10 never fails. It reports missing evidence, and missing evidence is ``unresolved``:
the package goes to a person, never to ``ready``.

**Prerequisites**, checked in this order. One that depends on a missing one (the
signature of a purchase order that is not on file) is not reported again.

- ``purchase_order`` (R1, R5): a PO revision is on file as of ``as_of``.
- ``po_signature`` (R1): the latest PO revision's signature block was read.
- ``po_configuration`` (R5): the controlling PO states a release-critical attribute.
- ``submittal`` (R2, R5): a submittal revision is on file.
- ``submittal_configuration`` (R5): the reviewed (or latest) revision states one too.
- ``review`` (R2, R3): a review stamp names a submittal revision on file.
- ``disposition`` (R3): every stamp on the reviewed revision has a disposition.
- ``review_date`` (R5, R6, R7): every stamp on the reviewed revision has a date.
- ``reviewer`` (R6): every stamp on the reviewed revision names its reviewer.
- ``authority_matrix`` (R4, R6, R9): an approval authority matrix is on file.
- ``documents_read`` (every rule): every document on file was classified and read. A
  scan with no text layer, a photo or a file of unknown kind may be the very revision,
  stamp or addendum that changes the decision (a PO revision only on paper would leave
  R1 reading the one before it), so each one holds the package until a person supplies a
  legible copy or says what it is. A classified purchase order, submittal, transmittal,
  or addendum that yields no usable record also holds the package. For a contract
  or contract letter without extracted clauses, R10 holds on cited withholding
  language. An email stop notice goes to the buyer when its message or thread names
  the package or controlling PO. Duplicates and documents read and set aside by
  ingestion are excluded.
- ``lead_time_basis`` (release window): when a supplier quote for the package is on
  file, the latest one states its lead time, what starts the clock and whether the weeks
  are calendar or working weeks (SPEC §18, case 8). The hand-off goes to the supplier
  with the quote's own question. A package with no quote on file is not held here; the
  release window reports that.

**Extraction issues.** A value the document prints but the extractor could not keep
(not grounded, conflicting, ambiguous or unreadable) is a prerequisite without a source
when a decision depends on that field: a deciding PO, submittal or stamp field, an
authority row or delegation, an addendum or release authorization, the commercial
status, or a release-critical attribute. Several of these read permissively when absent
(an unread value limit looks like "no limit", an unread attribute like "not stated"),
so R10 is what stops a dropped value from passing silently. Issues whose reason is
``missing`` or ``empty`` are not reported: the document does not print the field, and
the rule that needs it already treats it as absent. An unmapped electrical rating in
the controlling PO or reviewed submittal goes to the engineer of record. Duplicate
documents, stamps on superseded revisions, addenda for other package types and releases
of other packages are skipped.

Commercial prerequisites are not listed: R8 fails on them itself. Ambiguous PO or
submittal chains are R1's and R2's to report; R10 only asks whether a source exists.

**Passes** when everything is present, citing one source for each prerequisite.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from releasegate_core.catalog import CatalogError, load_catalog
from releasegate_core.enums import ClockBasis, DocType, ExtractionMethod, Role, RuleId, WeekType
from releasegate_core.evidence import Evidence
from releasegate_core.records import (
    ExtractionIssue,
    Grounded,
    PoRevision,
    Quote,
    SubmittalRevision,
)
from releasegate_rules.checks.inputs import controlling_records
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ControllingRecords, ResolutionStatus
from releasegate_rules.result import HandoffHint, RuleResult, collect_evidence
from releasegate_rules.revisions import same_revision
from releasegate_rules.rule import Rule

_DECISIVE = frozenset(
    {
        # purchase order
        "po_number",
        "revision",
        "revision_date",
        "executed",
        "status",
        "supersedes",
        "total_value",
        # submittal and review stamp
        "submittal_number",
        "stamp.submittal_number",
        "stamp.applies_to_revision",
        "stamp.disposition",
        "stamp.reviewer_name",
        "stamp.reviewer_role",
        "stamp.stamp_date",
        "transmittal.disposition",
        "transmittal.revision",
        "transmittal.submittal_number",
        "transmittal.transmittal_date",
        # authority matrix and delegations
        "person_name",
        "role",
        "package_types",
        "actions",
        "value_limit",
        "effective_date",
        "end_date",
        "from_person",
        "to_person",
        "start_date",
        # addenda
        "issue_date",
        "affected_package_types",
        "changes",
        # early or partial release
        "signer_name",
        "signer_role",
        "signed_date",
        "signed_at",
        "scope_text",
        "sections",
        "valid_from",
        "valid_until",
        # commercial status
        "price_confirmed",
        "deposit_paid",
    }
)
"""Record fields a rule decides on. ``attributes.<key>`` and ``changes.<key>`` count
when the key is release-critical for the package type."""

COPY = "copy"
"""Issue reason ingestion gives a scan whose revision is also filed with a text layer: the
original is read instead, so the scan's own reading errors do not hold the package. Its
stamp still counts, unless ingestion set that aside too (field ``stamp``) because it
reads the same disposition as the original's."""

_ABSENT = frozenset({"missing", "empty"})
"""Reasons that mean the document does not print the field at all."""


@dataclass(frozen=True, slots=True)
class _Gap:
    code: str
    subject: str
    detail: str
    handoff: HandoffHint
    evidence: tuple[Evidence, ...] = ()
    fields: frozenset[tuple[str, str]] = frozenset()
    """``(doc_id, field)`` pairs this gap already reports, so an extraction issue on
    the same field is not reported twice."""


def _criticality(ctx: RuleContext) -> dict[str, bool] | None:
    """Release-critical flag per catalog attribute key, or ``None`` without a catalog."""
    package_type = ctx.records.package_type
    try:
        catalog = load_catalog(package_type)
    except CatalogError:
        return None
    settings = ctx.policy.configuration
    return {
        a.key: settings.is_critical(package_type, a.key, a.release_critical)
        for a in catalog.attributes
    }


def _critical_attribute(
    record: PoRevision | SubmittalRevision, critical: dict[str, bool] | None
) -> Grounded[str] | None:
    """The first release-critical attribute the record states, in catalog order."""
    if critical is None:
        return next(iter(record.attributes.values()), None)
    keys = [k for k, decides in critical.items() if decides and k in record.attributes]
    return record.attributes[keys[0]] if keys else None


def _decisive(field: str, critical: dict[str, bool] | None) -> bool:
    head, _, key = field.partition(".")
    if head in ("attributes", "changes") and key:
        return critical is None or critical.get(key, False)
    return field in _DECISIVE


def _tag(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _latest_quotes(ctx: RuleContext) -> list[Quote]:
    """The package's latest quotes known as of ``as_of``: undated ones always count."""
    package = _tag(ctx.records.package_id)
    today = ctx.as_of_date
    mine = [
        q
        for q in ctx.records.quotes
        if (q.package_tag is None or _tag(q.package_tag.value) == package)
        and (q.quote_date is None or q.quote_date.value <= today)
    ]
    dated = [q.quote_date.value for q in mine if q.quote_date is not None]
    newest = max(dated, default=None)
    return [q for q in mine if q.quote_date is None or q.quote_date.value == newest]


def _unstated_basis(quote: Quote) -> list[str]:
    missing: list[str] = []
    if quote.lead_time_min_weeks is None or quote.lead_time_max_weeks is None:
        missing.append("the lead time in weeks")
    basis = quote.clock_basis
    if basis is None or basis.value is ClockBasis.UNSTATED or quote.ambiguities:
        missing.append("what event starts the lead-time clock")
    if quote.week_type is None or quote.week_type.value is WeekType.UNSTATED:
        missing.append("whether the weeks are calendar or working weeks")
    return missing


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " or " + items[-1]


def _words(key: str) -> str:
    return key.replace("_", " ")


def _ev[T](value: Grounded[T] | None) -> Evidence | None:
    return None if value is None else value.evidence


class EvidenceComplete(Rule):
    id = RuleId.R10

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        controlling = controlling_records(ctx)
        critical = _criticality(ctx)
        present: dict[str, list[Evidence]] = {}
        gaps: list[_Gap] = []
        self._purchase_order(controlling, critical, present, gaps)
        self._submittal(controlling, critical, present, gaps)
        self._authority(ctx, present, gaps)
        self._lead_time(ctx, present, gaps)
        self._email_release_holds(ctx, controlling.po.controlling, gaps)
        self._unread(ctx, gaps)
        self._withheld_release(ctx, gaps)
        self._unmapped_ratings(ctx, controlling, gaps)
        covered = {pair for gap in gaps for pair in gap.fields}
        issues = [
            issue
            for issue in self._issues(ctx, controlling, critical)
            if (issue.doc_id, issue.field) not in covered
        ]
        listed = ",".join(present)
        evidence = collect_evidence(*present.values())
        if gaps or issues or evidence is None:
            results = [
                self.unresolved(
                    code=gap.code,
                    detail=gap.detail,
                    evidence=gap.evidence,
                    subject=gap.subject,
                    inputs={"present": listed},
                    handoff=gap.handoff,
                )
                for gap in gaps
            ]
            results += [self._issue(issue, listed) for issue in issues]
            if not results:  # only reachable if no prerequisite at all could be cited
                results.append(
                    self.unresolved(
                        code="R10.no_sources",
                        detail="No prerequisite of the release rules could be cited.",
                        inputs={"present": listed},
                        handoff=HandoffHint(
                            role=Role.DOCUMENT_CONTROLLER,
                            reason="No source document for the package could be cited.",
                            evidence_needed="The purchase order, submittal, review stamp "
                            "and authority matrix for the package.",
                        ),
                    )
                )
            return results
        return [
            self.passed(
                code="R10.complete",
                detail="Every prerequisite the release rules depend on has a source: "
                + ", ".join(_words(k) for k in present)
                + ".",
                evidence=evidence,
                inputs={"present": listed},
            )
        ]

    def _purchase_order(
        self,
        controlling: ControllingRecords,
        critical: dict[str, bool] | None,
        present: dict[str, list[Evidence]],
        gaps: list[_Gap],
    ) -> None:
        po = controlling.po
        if po.status is ResolutionStatus.MISSING:
            gaps.append(
                _Gap(
                    code="R10.po_missing",
                    subject="purchase_order",
                    detail="No purchase order revision for the package is on file.",
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason="No purchase order for the package is on file.",
                        evidence_needed="Every revision of the purchase order, with its "
                        "signature page.",
                    ),
                )
            )
            return
        latest = po.latest
        if latest is None:
            # The chain is ambiguous; R1 asks which revision controls. Each one is a source.
            if po.superseded:
                present["purchase_order"] = [ref.evidence for ref in po.superseded]
            return
        number = po.po_number or "the purchase order"
        revision = latest.revision.value
        present["purchase_order"] = [latest.revision.evidence]
        if latest.executed is None:
            gaps.append(
                _Gap(
                    code="R10.po_signature_unread",
                    subject="po_signature",
                    detail=f"The signature block of revision {revision} of {number} was not "
                    "read, so whether it is executed has no source.",
                    evidence=(latest.revision.evidence,),
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"The signature block of revision {revision} of {number} was "
                        "not read.",
                        evidence_needed=f"A clear copy of the signature page of revision "
                        f"{revision} of {number}.",
                    ),
                    fields=frozenset({(latest.doc_id, "executed")}),
                )
            )
        else:
            present["po_signature"] = [latest.executed.evidence]
        source = po.controlling or latest
        stated = _critical_attribute(source, critical)
        if stated is None:
            gaps.append(
                _Gap(
                    code="R10.po_configuration_missing",
                    subject="po_configuration",
                    detail=f"Revision {source.revision.value} of {number} states no "
                    "release-critical attribute, so the configuration check has nothing "
                    "to compare.",
                    evidence=(source.revision.evidence,),
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason="The purchase order states no release-critical configuration.",
                        evidence_needed=f"The lines and technical attributes of revision "
                        f"{source.revision.value} of {number}.",
                    ),
                )
            )
        else:
            present["po_configuration"] = [stated.evidence]

    def _submittal(
        self,
        controlling: ControllingRecords,
        critical: dict[str, bool] | None,
        present: dict[str, list[Evidence]],
        gaps: list[_Gap],
    ) -> None:
        sub = controlling.submittal
        if sub.status is ResolutionStatus.MISSING:
            gaps.append(
                _Gap(
                    code="R10.submittal_missing",
                    subject="submittal",
                    detail="No submittal revision for the package is on file.",
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="No submittal for the package is on file.",
                        evidence_needed="Every revision of the submittal, with its review "
                        "stamp and transmittal.",
                    ),
                )
            )
            return
        number = f"submittal {sub.submittal_number}" if sub.submittal_number else "the submittal"
        shown = sub.reviewed or sub.latest
        if shown is None:
            # The chain is ambiguous; R2 asks which revision controls.
            if sub.superseded:
                present["submittal"] = [ref.evidence for ref in sub.superseded]
        else:
            present["submittal"] = [shown.revision.evidence]
            stated = _critical_attribute(shown, critical)
            if stated is None:
                gaps.append(
                    _Gap(
                        code="R10.submittal_configuration_missing",
                        subject="submittal_configuration",
                        detail=f"Revision {shown.revision.value} of {number} states no "
                        "release-critical attribute, so the configuration check has "
                        "nothing to compare.",
                        evidence=(shown.revision.evidence,),
                        handoff=HandoffHint(
                            role=Role.DOCUMENT_CONTROLLER,
                            reason="The submittal states no release-critical configuration.",
                            evidence_needed=f"The rating and configuration sheets of "
                            f"revision {shown.revision.value} of {number}.",
                        ),
                    )
                )
            else:
                present["submittal_configuration"] = [stated.evidence]
        named = [s.applies_to_revision for s in sub.stamps if s.applies_to_revision is not None]
        if sub.reviewed is None or not named:
            gaps.append(
                _Gap(
                    code="R10.review_missing",
                    subject="review",
                    detail=f"No review stamp names a revision of {number} on file.",
                    evidence=(shown.revision.evidence,) if shown is not None else (),
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"No review of {number} is on file.",
                        evidence_needed=f"The stamped review of the latest revision of {number}.",
                    ),
                )
            )
            return
        rev = sub.reviewed.revision.value
        present["review"] = [n.evidence for n in named]
        stamps = sub.stamps
        read: list[tuple[str, str, str, list[Evidence | None]]] = [
            ("disposition", "disposition", "disposition", [_ev(s.disposition) for s in stamps]),
            ("review_date", "date", "stamp_date", [_ev(s.stamp_date) for s in stamps]),
            (
                "reviewer",
                "reviewer's name",
                "reviewer_name",
                [_ev(s.reviewer_name) for s in stamps],
            ),
        ]
        for key, label, field, cited in read:
            unread = [s for s, e in zip(stamps, cited, strict=True) if e is None]
            if not unread:
                present[key] = [e for e in cited if e is not None]
                continue
            docs = ", ".join(dict.fromkeys(s.doc_id for s in unread))
            gaps.append(
                _Gap(
                    code=f"R10.{key}_unread",
                    subject=key,
                    detail=f"The {label} on the review stamp in {docs} for revision {rev} of "
                    f"{number} was not read.",
                    evidence=tuple(
                        s.applies_to_revision.evidence for s in unread if s.applies_to_revision
                    ),
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"The {label} on a review stamp of {number} was not read.",
                        evidence_needed=f"A rescan or the native copy of the stamp in "
                        f"{unread[0].doc_id}, with its {label} legible.",
                    ),
                    fields=frozenset((s.doc_id, f"stamp.{field}") for s in unread),
                )
            )

    def _authority(
        self, ctx: RuleContext, present: dict[str, list[Evidence]], gaps: list[_Gap]
    ) -> None:
        rows = ctx.records.authority_entries
        if not rows:
            gaps.append(
                _Gap(
                    code="R10.authority_matrix_missing",
                    subject="authority_matrix",
                    detail="No approval authority matrix is on file, so no signer's "
                    "authority can be checked.",
                    handoff=HandoffHint(
                        role=Role.PROJECT_MANAGER,
                        reason="No approval authority matrix is on file.",
                        evidence_needed="The approval authority matrix in force for the project.",
                    ),
                )
            )
            return
        first: dict[str, Evidence] = {}
        for row in rows:
            first.setdefault(row.doc_id, row.person_name.evidence)
        present["authority_matrix"] = list(first.values())

    def _unread(self, ctx: RuleContext, gaps: list[_Gap]) -> None:
        records = ctx.records
        reasons = {
            i.doc_id: i.detail or "its kind could not be told"
            for i in records.issues
            if i.field == "doc_type" and i.reason == "unknown"
        }
        headings = {i.doc_id: i.evidence for i in records.issues if i.reason == "no_usable_records"}
        set_aside = {i.doc_id for i in records.issues if i.reason in {COPY, "other_package"}}
        stamped = {
            s.doc_id
            for s in records.stamps
            if s.disposition is not None
            or s.applies_to_revision is not None
            or s.submittal_number is not None
        }
        read_controlling = {
            DocType.PURCHASE_ORDER: {r.doc_id for r in records.po_revisions},
            DocType.SUBMITTAL: stamped | {r.doc_id for r in records.submittal_revisions},
            DocType.TRANSMITTAL: stamped
            | {r.doc_id for r in records.transmittals if r.has_evidence},
        }
        read_addenda = {a.doc_id for a in records.addenda}
        for document in records.documents:
            doc_id = document.doc_id
            kind = document.doc_type
            if document.duplicate_of is not None:
                continue
            name = document.file_name or doc_id
            needed = f"A native PDF or a legible rescan of {name}, or a note saying what it is."
            if kind is DocType.ADDENDUM and doc_id not in read_addenda:
                why = "it looks like an addendum, but its number and changes could not be read"
            elif kind is DocType.UNKNOWN:
                why = reasons.get(doc_id, "its kind could not be told")
            elif (
                kind in read_controlling
                and doc_id not in set_aside
                and doc_id not in read_controlling[kind]
            ):
                why = f"it was classified as a {_words(kind.value)} but yielded no usable records"
                needed = (
                    f"The complete source for {name}, with its identifying revision and "
                    "any release status or review disposition."
                )
            else:
                continue
            gaps.append(
                _Gap(
                    code="R10.document_unread",
                    subject=f"document:{document.doc_id}",
                    detail=f"{name} could not be read ({why}). What it says is not known, "
                    "and it may change the decision.",
                    evidence=headings.get(doc_id, ()),
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason=f"{name} could not be read ({why}).",
                        evidence_needed=needed,
                    ),
                    fields=frozenset({(document.doc_id, "doc_type")}),
                )
            )

    def _withheld_release(self, ctx: RuleContext, gaps: list[_Gap]) -> None:
        contracts = {clause.doc_id for clause in ctx.records.contract_clauses}
        owner = next(
            (
                role
                for role in ctx.policy.early_release.authorized_roles
                if role in {Role.OWNER_REPRESENTATIVE, Role.CONTRACTS_MANAGER}
            ),
            Role.CONTRACTS_MANAGER,
        )
        for issue in ctx.records.issues:
            if (
                issue.field != "contract.release"
                or issue.reason != "release_withheld"
                or not issue.evidence
            ):
                continue
            doc = ctx.records.document(issue.doc_id)
            if (
                doc is None
                or doc.doc_type is not DocType.CONTRACT
                or doc.duplicate_of is not None
                or doc.doc_id in contracts
                or (doc.received_at is not None and doc.received_at > ctx.as_of)
            ):
                continue
            name = doc.file_name or doc.doc_id
            reason = f"{name} contains language withholding release to manufacture."
            gaps.append(
                _Gap(
                    code="R10.release_withheld",
                    subject=f"document:{doc.doc_id}",
                    detail=reason,
                    evidence=issue.evidence,
                    handoff=HandoffHint(
                        role=owner,
                        reason=reason,
                        evidence_needed=f"Written confirmation that the release hold in {name} "
                        f"has been lifted for {ctx.records.package_id}, with consent to proceed.",
                        question=f"Has the release hold in {name} been lifted for "
                        f"{ctx.records.package_id}?",
                    ),
                )
            )

    def _email_release_holds(
        self, ctx: RuleContext, po: PoRevision | None, gaps: list[_Gap]
    ) -> None:
        package = ctx.records.package_id
        identifiers = {package.casefold()}
        if po is not None:
            identifiers.add(po.po_number.value.casefold())
        notices: dict[str, list[Evidence]] = {}
        for issue in ctx.records.issues:
            if issue.field != "email.release" or issue.reason != "release_withheld":
                continue
            scope = [e for e in issue.evidence[1:] if e.quote.casefold() in identifiers]
            if scope:
                notices.setdefault(issue.doc_id, []).extend((issue.evidence[0], *scope))
        for doc_id, cited in notices.items():
            doc = ctx.records.document(doc_id)
            if doc is None or (doc.received_at is not None and doc.received_at > ctx.as_of):
                continue
            name = doc.file_name or doc_id
            reason = f"{name} gives a stop, hold, or cancellation notice for {package}."
            gaps.append(
                _Gap(
                    code="R10.email_release_hold",
                    subject=f"document:{doc_id}",
                    detail=reason,
                    evidence=collect_evidence(cited) or (),
                    handoff=HandoffHint(
                        role=Role.BUYER,
                        reason=reason,
                        evidence_needed=f"Written confirmation of the current status for {package} "
                        "and authorization to resume manufacture if the notice is lifted.",
                        question=f"Does the notice in {name} still stop manufacture for {package}?",
                    ),
                )
            )

    def _unmapped_ratings(
        self, ctx: RuleContext, controlling: ControllingRecords, gaps: list[_Gap]
    ) -> None:
        sources = {
            record.doc_id
            for record in (
                controlling.po.controlling or controlling.po.latest,
                controlling.submittal.reviewed or controlling.submittal.latest,
            )
            if record is not None
        }
        for issue in ctx.records.issues:
            if (
                issue.field != "attributes.unmapped_rating"
                or issue.reason != "unknown_label"
                or issue.doc_id not in sources
            ):
                continue
            document = ctx.records.document(issue.doc_id)
            name = (document.file_name if document is not None else None) or issue.doc_id
            rating = issue.detail or "the unmapped electrical rating"
            reason = f"{name} lists {rating}, which could not be mapped to a known attribute."
            gaps.append(
                _Gap(
                    code="R10.unmapped_rating",
                    subject=f"{issue.doc_id}:{rating}",
                    detail=reason,
                    evidence=issue.evidence,
                    handoff=HandoffHint(
                        role=Role.ENGINEER_OF_RECORD,
                        reason=reason,
                        evidence_needed=f"Written clarification of what {rating} in {name} "
                        "specifies, with the corresponding requirement on the controlling "
                        "purchase order and the value on the approved submittal.",
                    ),
                )
            )

    def _lead_time(
        self, ctx: RuleContext, present: dict[str, list[Evidence]], gaps: list[_Gap]
    ) -> None:
        latest = _latest_quotes(ctx)
        if not latest:
            return
        stated: list[Evidence] = []
        recovered_terms: list[Evidence] = []
        for quote in latest:
            missing = _unstated_basis(quote)
            if not missing and quote.clock_basis is not None:
                stated.append(quote.clock_basis.evidence)
                recovered_terms.extend(
                    part.evidence
                    for part in (
                        quote.lead_time_min_weeks,
                        quote.lead_time_max_weeks,
                        quote.week_type,
                    )
                    if part is not None and part.evidence.method is ExtractionMethod.MODEL_EXTRACTED
                )
                continue
            name = quote.quote_number.value if quote.quote_number else quote.doc_id
            supplier = quote.supplier_name.value if quote.supplier_name else "the supplier"
            cited = tuple(
                e
                for e in (_ev(quote.lead_time_min_weeks), _ev(quote.quote_number))
                if e is not None
            )
            gaps.append(
                _Gap(
                    code="R10.lead_time_basis_unstated",
                    subject=f"quote:{quote.doc_id}",
                    detail=f"Quote {name} does not state {_join(missing)}, so the latest "
                    "release date cannot be computed."
                    + (f" {' '.join(quote.ambiguities)}" if quote.ambiguities else ""),
                    evidence=cited,
                    handoff=HandoffHint(
                        role=Role.SUPPLIER,
                        reason=f"Quote {name} does not state {_join(missing)}.",
                        evidence_needed=f"A written quote revision from {supplier} that "
                        f"states {_join(missing)}.",
                        question=quote.supplier_question,
                    ),
                )
            )
        if stated and len(stated) == len(latest):
            present["lead_time_basis"] = [*stated, *recovered_terms]

    def _issues(
        self,
        ctx: RuleContext,
        controlling: ControllingRecords,
        critical: dict[str, bool] | None,
    ) -> list[ExtractionIssue]:
        records = ctx.records
        reviewed = controlling.submittal.reviewed
        package = _tag(records.package_id)
        found: dict[tuple[str, str], ExtractionIssue] = {}
        copies = {i.doc_id for i in records.issues if i.reason == COPY}
        stamp_copies = {i.doc_id for i in records.issues if i.reason == COPY and i.field == "stamp"}
        for issue in records.issues:
            if (
                issue.reason in _ABSENT
                or issue.reason == "unknown_label"
                or not _decisive(issue.field, critical)
            ):
                continue
            document = records.document(issue.doc_id)
            if document is not None and document.duplicate_of is not None:
                continue
            if issue.doc_id in copies and not issue.field.startswith("stamp."):
                continue  # a scan set aside for its text-layer original
            if issue.doc_id in stamp_copies and issue.field.startswith("stamp."):
                continue  # and its stamp, which reads as the original's
            if any(
                a.doc_id == issue.doc_id
                and a.affected_package_types
                and a.affected_evidence is not None
                and records.package_type not in a.affected_package_types
                for a in records.addenda
            ):
                continue
            if any(
                r.doc_id == issue.doc_id
                and r.package_tag is not None
                and _tag(r.package_tag.value) != package
                for r in records.release_authorizations
            ):
                continue
            if issue.field.startswith("stamp.") and reviewed is not None:
                stamps = [s for s in records.stamps if s.doc_id == issue.doc_id]
                if stamps and all(
                    s.applies_to_revision is not None
                    and not same_revision(s.applies_to_revision.value, reviewed.revision.value)
                    for s in stamps
                ):
                    continue
            found.setdefault((issue.doc_id, issue.field), issue)
        return list(found.values())

    def _issue(self, issue: ExtractionIssue, listed: str) -> RuleResult:
        where = f", page {issue.page}" if issue.page else ""
        why = _words(issue.reason) + (f": {issue.detail}" if issue.detail else "")
        field = f"the {issue.field!r} field"
        return self.unresolved(
            code="R10.extraction_issue",
            detail=f"In {issue.doc_id}{where}, {field} is printed but could not be kept "
            f"({why}), and a release rule decides on it.",
            subject=f"{issue.doc_id}:{issue.field}",
            inputs={"present": listed, "field": issue.field, "reason": issue.reason},
            handoff=HandoffHint(
                role=Role.DOCUMENT_CONTROLLER,
                reason=f"In {issue.doc_id}, {field} could not be read reliably.",
                evidence_needed=f"A legible or native copy of {issue.doc_id}{where}, with "
                f"{field} readable.",
            ),
        )
