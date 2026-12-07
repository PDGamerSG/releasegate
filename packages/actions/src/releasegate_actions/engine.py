"""``draft_actions``: turn one package's specialist outputs into drafts (SPEC §5, tool 9).

The engine is deterministic Python with no model call and no network access. It reads
the findings and hand-offs of the envelopes it is given and writes four kinds of draft:

* **Release letter**, to the supplier. Written during ``assess_package`` when its
  verified readiness is ``ready`` or ``ready_partial``, its matching window is firm,
  and no input reports a failing or unresolved check.
* **Resubmittal request**, to the supplier. One point per failing submittal check:
  a disposition (R3) or a configuration attribute (R5).
* **Approval request**, to the approving role a hand-off names, when the hand-off asks
  for an approval rather than an answer.
* **RFI**, to the role a hand-off names, for every other hand-off.

Each point keeps the run, tool and rule it comes from, and cites the evidence of the
findings behind it. Drafts are grouped by kind and recipient, so one recipient gets one
request listing everything they must provide. Nothing is ever sent.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Final

from pydantic import ValidationError

from releasegate_actions.templates import (
    KIND_ORDER,
    MISSING,
    NOT_SENT,
    PARTIAL,
    SYNTHETIC,
    TEMPLATES,
    fill,
    role_name,
    sentence,
)
from releasegate_core.drafts import Draft, DraftActionsResult, DraftPoint, DraftRequest, DraftSource
from releasegate_core.enums import (
    DraftKind,
    EnvelopeStatus,
    EvidenceKind,
    Role,
    RuleId,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.release_window import ReleaseWindowResult, same_assessment_inputs

SUBMITTAL_RULES: Final = frozenset({"R3", "R5", "configuration"})
"""Rule families whose failure the supplier fixes by resubmitting."""
APPROVAL_RULES: Final = frozenset({"R6", "R9"})
"""Rule families whose hand-offs ask for an approval or an authorization."""
APPROVER_ROLES: Final = frozenset(
    {
        Role.ENGINEER_OF_RECORD,
        Role.OWNER_REPRESENTATIVE,
        Role.PROJECT_ENGINEER,
        Role.PROJECT_MANAGER,
    }
)
RULE_FAMILIES: Final[dict[str, tuple[str, ...]]] = {
    "R1": ("controlling_po",),
    "R2": ("controlling_submittal",),
    "R4": ("notes",),
    "R5": ("configuration",),
    "R6": ("authority",),
    "R9": ("authority",),
}
"""Finding rule names, per hand-off rule, that specialists 2 to 5 use for that rule."""
BLOCKING_STATUSES: Final = frozenset(
    {EnvelopeStatus.BLOCKED, EnvelopeStatus.NEEDS_HUMAN, EnvelopeStatus.ERROR}
)
READY_STATUSES: Final = frozenset({EnvelopeStatus.READY, EnvelopeStatus.READY_PARTIAL})


class DraftInputError(ValueError):
    """The envelopes cannot be drafted from together."""


@dataclass
class _Point:
    text: str
    sources: list[DraftSource] = field(default_factory=list[DraftSource])
    evidence: list[Evidence] = field(default_factory=list[Evidence])

    def merge(self, sources: Iterable[DraftSource], evidence: Iterable[Evidence]) -> None:
        self.sources += [s for s in sources if s not in self.sources]
        self.evidence += [e for e in evidence if e not in self.evidence]


@dataclass
class _Draft:
    kind: DraftKind
    to_role: Role
    points: dict[str, _Point] = field(default_factory=dict[str, _Point])

    def add(self, text: str, sources: Iterable[DraftSource], evidence: Iterable[Evidence]) -> None:
        self.points.setdefault(text, _Point(text)).merge(sources, evidence)


@dataclass
class _Plan:
    drafts: dict[tuple[DraftKind, Role], _Draft] = field(
        default_factory=dict[tuple[DraftKind, Role], _Draft]
    )
    cited: list[Finding] = field(default_factory=list[Finding])

    def draft(self, kind: DraftKind, to_role: Role) -> _Draft:
        return self.drafts.setdefault((kind, to_role), _Draft(kind, to_role))

    def cite(self, findings: Iterable[Finding]) -> None:
        self.cited += [f for f in findings if f not in self.cited]


def draft_actions(
    request: DraftRequest, *, verified_assessment: bool = False, run_id: str | None = None
) -> Envelope:
    """Draft the letters and requests one package's specialist outputs call for.

    Set ``verified_assessment`` only inside the assessment that read the source files
    and computed these envelopes. Matching hashes alone cannot authenticate quotes.

    Raises :class:`DraftInputError` when the envelopes name different projects or
    packages, or include an earlier ``draft_actions`` output.
    """
    started = perf_counter()
    envelopes = request.envelopes
    project, package = _scope(envelopes)
    synthetic = any(e.synthetic_data for e in envelopes)
    plan = _Plan()
    withheld: list[str] = []

    verdict, release_hold = _ready_verdict(envelopes, withheld, verified_assessment)
    if verdict is not None:
        _plan_release_letter(plan, verdict)
    for envelope in envelopes:
        _plan_resubmittal(plan, envelope)
        _plan_handoffs(plan, envelope)

    partial = verdict is not None and verdict.status is EnvelopeStatus.READY_PARTIAL
    drafts = [
        _render(d, project=project, package=package, synthetic=synthetic, partial=partial)
        for d in sorted(plan.drafts.values(), key=lambda d: KIND_ORDER.index(d.kind))
    ]
    handoffs = [
        Handoff(
            role=d.from_role,
            reason=f"{TEMPLATES[d.kind].title} to the {role_name(d.to_role)} is drafted "
            "and not sent",
            evidence_needed="a person's review and approval of the draft; that person sends it",
        )
        for d in drafts
    ]
    if release_hold is not None:
        handoffs.insert(0, release_hold)
    floor = min(e.confidence for e in envelopes)
    return Envelope(
        tool=ToolName.DRAFT_ACTIONS,
        run_id=run_id or new_id(IdPrefix.RUN),
        as_of=max(e.as_of for e in envelopes),
        project_id=project,
        package_id=package,
        synthetic_data=synthetic,
        status=EnvelopeStatus.OK,
        confidence=floor,
        confidence_basis=["deterministic_templates", "source_confidence_floor"],
        summary=_summary(drafts, withheld),
        findings=plan.cited,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result=DraftActionsResult(drafts=drafts, withheld=withheld).model_dump(mode="json"),
        timing_ms=round((perf_counter() - started) * 1000),
    )


def _scope(envelopes: list[Envelope]) -> tuple[str | None, str | None]:
    if any(e.tool is ToolName.DRAFT_ACTIONS for e in envelopes):
        raise DraftInputError("draft_actions output cannot be drafted from again")
    projects = {e.project_id for e in envelopes if e.project_id}
    packages = {e.package_id for e in envelopes if e.package_id}
    if len(projects) > 1 or len(packages) > 1:
        raise DraftInputError(
            "every envelope must be for the same project and package; got "
            f"projects {sorted(projects)} and packages {sorted(packages)}"
        )
    return next(iter(projects), None), next(iter(packages), None)


def _ready_verdict(
    envelopes: list[Envelope], withheld: list[str], verified_assessment: bool
) -> tuple[Envelope | None, Handoff | None]:
    verdicts = [e for e in envelopes if e.tool is ToolName.CHECK_RELEASE_READINESS]
    ready = [e for e in verdicts if e.status in READY_STATUSES]
    if not ready:
        return None, None
    verdict = ready[0]
    hold = _release_hold(verdict, envelopes, verified_assessment)
    if hold is not None:
        withheld.append(f"Release letter withheld: {hold.reason}")
        return None, hold

    reasons = [
        f"{e.tool.value} reports {e.status.value}"
        for e in envelopes
        if e.status in BLOCKING_STATUSES
    ]
    if len(verdicts) > 1:
        reasons.append(f"{len(verdicts)} readiness verdicts were given; send only the latest")
    reasons += [
        f"{e.tool.value} finding {f.rule} is {f.status.value}"
        for e in envelopes
        for f in e.findings
        if f.status is not RuleStatus.PASS
    ]
    if reasons:
        withheld.append("Release letter withheld: " + "; ".join(dict.fromkeys(reasons)))
        return None, None
    return verdict, None


def _release_hold(
    verdict: Envelope, envelopes: list[Envelope], verified_assessment: bool
) -> Handoff | None:
    if not verified_assessment:
        reason = "A release letter can be drafted only by assess_package from the source files."
    else:
        windows = [e for e in envelopes if e.tool is ToolName.COMPUTE_RELEASE_WINDOW]
        if not windows:
            reason = "The readiness verdict needs a firm release window from the same assessment."
        elif len(windows) > 1:
            reason = "Multiple release windows were supplied for the readiness verdict."
        else:
            window = windows[0]
            try:
                result = ReleaseWindowResult.model_validate(window.result)
            except ValidationError:
                reason = "The supplied release window is incomplete or invalid."
            else:
                if not same_assessment_inputs(verdict, window, result):
                    reason = "The readiness verdict and window must use the same assessment inputs."
                elif window.status is EnvelopeStatus.OK:
                    return None
                elif window.handoff is not None:
                    return window.handoff
                else:
                    reason = window.summary
    return Handoff(
        role=Role.BUYER,
        reason=reason,
        evidence_needed="A readiness verdict and firm window from assess_package using the "
        "current source files and assessment date.",
    )


def _source(envelope: Envelope, rule: str, status: RuleStatus | None) -> DraftSource:
    return DraftSource(run_id=envelope.run_id, tool=envelope.tool, rule=rule, status=status)


def _plan_release_letter(plan: _Plan, verdict: Envelope) -> None:
    letter = plan.draft(DraftKind.RELEASE_LETTER, Role.SUPPLIER)
    for rule in RuleId:
        for finding in (f for f in verdict.findings if f.rule == rule.value):
            letter.add(
                f"{rule.value}: {sentence(finding.detail)}",
                [_source(verdict, finding.rule, finding.status)],
                finding.evidence,
            )
            plan.cite([finding])


def _family(rule: str) -> str:
    return rule.split(".", 1)[0]


def _plan_resubmittal(plan: _Plan, envelope: Envelope) -> None:
    failing = [
        f
        for f in envelope.findings
        if f.status is RuleStatus.FAIL and _family(f.rule) in SUBMITTAL_RULES
    ]
    for finding in failing:
        plan.draft(DraftKind.RESUBMITTAL_REQUEST, Role.SUPPLIER).add(
            sentence(finding.detail),
            [_source(envelope, finding.rule, finding.status)],
            finding.evidence,
        )
    plan.cite(failing)


def _handoffs_of(envelope: Envelope) -> list[Handoff]:
    if envelope.handoffs:
        return envelope.handoffs
    return [envelope.handoff] if envelope.handoff is not None else []


def _kind_for(handoff: Handoff) -> DraftKind:
    if handoff.role is Role.SUPPLIER:
        return (
            DraftKind.RESUBMITTAL_REQUEST
            if _family(handoff.rule or "") in SUBMITTAL_RULES
            else DraftKind.RFI
        )
    asks_approval = handoff.role is Role.ENGINEER_OF_RECORD or (
        _family(handoff.rule or "") in APPROVAL_RULES
    )
    if handoff.question is None and asks_approval and handoff.role in APPROVER_ROLES:
        return DraftKind.APPROVAL_REQUEST
    return DraftKind.RFI


def _findings_behind(envelope: Envelope, handoff: Handoff) -> list[Finding]:
    """The failing or unresolved findings a hand-off was raised for."""
    open_findings = [f for f in envelope.findings if f.status is not RuleStatus.PASS]
    exact = [f for f in open_findings if f.detail == handoff.reason]
    if exact or handoff.rule is None:
        return exact
    names = {handoff.rule, *RULE_FAMILIES.get(handoff.rule, ())}
    return [f for f in open_findings if f.rule in names or _family(f.rule) in names]


def _plan_handoffs(plan: _Plan, envelope: Envelope) -> None:
    for handoff in _handoffs_of(envelope):
        behind = _findings_behind(envelope, handoff)
        # "Needed:" keeps the hand-off's own capitalization: lowercasing its first word
        # would also lowercase a name or a tag that starts it.
        text = f"{sentence(handoff.reason)} Needed: {sentence(handoff.evidence_needed)}"
        if handoff.question:
            text += f" Question: {handoff.question}"
        sources = [_source(envelope, handoff.rule or "handoff", None)]
        sources += [_source(envelope, f.rule, f.status) for f in behind]
        evidence = [e for f in behind for e in f.evidence]
        plan.draft(_kind_for(handoff), handoff.role).add(text, sources, evidence)
        plan.cite(behind)


def _from_role(to_role: Role) -> Role:
    """The buyer runs the release board and sends; a request to the buyer goes from the PM."""
    return Role.PROJECT_MANAGER if to_role is Role.BUYER else Role.BUYER


def _render(
    plan: _Draft, *, project: str | None, package: str | None, synthetic: bool, partial: bool
) -> Draft:
    template = TEMPLATES[plan.kind]
    citations: list[Evidence] = []
    points: list[DraftPoint] = []
    for point in plan.points.values():
        cites: list[int] = []
        for evidence in point.evidence:
            if evidence not in citations:
                citations.append(evidence)
            cites.append(citations.index(evidence) + 1)
        points.append(DraftPoint(text=point.text, sources=point.sources, cites=cites))
    from_role = _from_role(plan.to_role)
    scope = " ".join(p for p in (project, package) if p) or "package not named"
    subject = f"{template.title}: {scope}"
    opening = fill(template.opening, project=project, package=package)
    if plan.kind is DraftKind.RELEASE_LETTER and partial:
        opening += " " + PARTIAL
    lines = [NOT_SENT]
    if synthetic:
        lines.append(SYNTHETIC)
    lines += [
        f"To: {role_name(plan.to_role)}",
        f"From: {role_name(from_role)}, who reviews, approves and sends this draft",
        f"Subject: {subject}",
        "",
        opening,
        "",
    ]
    for number, point in enumerate(points, start=1):
        marks = "".join(f"[{c}]" for c in point.cites) if point.cites else f"({MISSING})"
        lines.append(f"{number}. {point.text} {marks}")
    lines += ["", fill(template.closing, project=project, package=package)]
    if citations:
        lines += ["", "Sources"]
        lines += [f"[{n}] {_cite_line(e)}" for n, e in enumerate(citations, start=1)]
    return Draft(
        draft_id=new_id(IdPrefix.DRAFT),
        kind=plan.kind,
        project_id=project,
        package_id=package,
        to_role=plan.to_role,
        from_role=from_role,
        subject=subject,
        points=points,
        citations=citations,
        body="\n".join(lines) + "\n",
        synthetic_data=synthetic,
    )


def _cite_line(evidence: Evidence) -> str:
    quote = f'"{evidence.quote}"'
    if evidence.kind is not EvidenceKind.DOCUMENT:
        source = f" {evidence.source}" if evidence.source else ""
        return f"{evidence.kind.value}{source}: {quote}"
    if evidence.page is not None:
        where = f"page {evidence.page}"
    elif evidence.row is not None:
        where = f"{evidence.sheet or 'sheet'} row {evidence.row}"
    else:
        where = evidence.locator or "document"
    digest = (evidence.sha256 or "")[:12]
    return f"{evidence.doc_id}, {where}: {quote} (sha256 {digest})"


def _summary(drafts: list[Draft], withheld: list[str]) -> str:
    if not drafts:
        text = (
            "Nothing to draft: no input carries a ready verdict, a failing submittal check "
            "or a hand-off."
        )
    else:
        parts = [
            f"{TEMPLATES[d.kind].title.lower()} to the {role_name(d.to_role)} "
            f"({len(d.points)} point{'s' if len(d.points) != 1 else ''})"
            for d in drafts
        ]
        text = (
            f"{len(drafts)} draft{'s' if len(drafts) != 1 else ''}, none sent: "
            + "; ".join(parts)
            + "."
        )
    if withheld:
        text += " " + " ".join(withheld)
    return text


__all__ = ["DraftInputError", "draft_actions"]
