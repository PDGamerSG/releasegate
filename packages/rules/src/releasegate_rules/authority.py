"""``check_authority`` (SPEC §5, tool 4): was each signer authorized on that date?

**Acts.** Two kinds of signature are checked:
- every stamp on the reviewed submittal revision (tool 2) is an *approval*, action
  ``approve_submittal``;
- every written early or partial release authorization for the package is a *release*,
  action ``early_release``.

Each act has a signer, a date, the package type and the order value, which is the
controlling PO's total.

**Paths.** A signer is authorized through a matrix row or a delegation.
- A *matrix row* authorizes the act when it names the signer, allows the action, covers
  the package type, is in force on the date, and its value limit is not below the order
  value.
- A *delegation* authorizes the act when it names the signer as delegate, its window
  holds the date, and it covers the action, package type and value. The delegator must
  also hold that authority in the matrix: nobody delegates more than they have.
- The window is checked in the delegation's own time zone when the act has a send time
  (an email), so a message sent late on the last day still counts.
- Windows and validity dates are inclusive.

**Verdicts.**
- ``authorized`` when any path authorizes the act.
- ``unknown`` when no path authorizes it but one might with a value that could not be
  read, such as a missing date, value, window or action list, or a name that matches
  only loosely. It is also ``unknown`` when there is no matrix at all.
- ``not_authorized`` otherwise, with every path's reason. One example is a delegation
  that ended the day before the signature (adversarial case 5).

**Required roles.** The project policy names the roles whose approval every package
needs: the engineer of record, plus the owner's representative for owner-furnished
(OFCI) packages. A role is covered by an authorized approval in that role, the role
held through the matrix row or the delegation, not the role the stamp prints.

Names match after dropping case, punctuation, honorifics and word order. "C. Lindqvist"
against "Carys Lindqvist" is neither a match nor a mismatch: the identity is unclear and
a person must confirm it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_core.enums import (
    AuthorityAction,
    EnvelopeStatus,
    PackageType,
    Role,
    RuleStatus,
    ToolName,
)
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.policy import Policy
from releasegate_core.records import (
    AuthorityEntry,
    Delegation,
    Grounded,
    PackageRecords,
    ReleaseAuthorization,
    Stamp,
)
from releasegate_rules.controlling import ControllingRecords


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Verdict(StrEnum):
    AUTHORIZED = "authorized"
    NOT_AUTHORIZED = "not_authorized"
    UNKNOWN = "unknown"


class Basis(StrEnum):
    MATRIX = "matrix"
    DELEGATION = "delegation"


class ActKind(StrEnum):
    APPROVAL = "approval"
    """A review stamp on the reviewed submittal revision."""
    RELEASE = "release"
    """A written early or partial release authorization."""
    NOTE_CLOSURE = "note_closure"
    """A response that closes a release-blocking review note (tool 5)."""


class Unknown(StrEnum):
    """Why a path could neither authorize nor refuse an act."""

    NO_MATRIX = "no_matrix"
    SIGNER_UNREADABLE = "signer_unreadable"
    IDENTITY_UNCLEAR = "identity_unclear"
    DATE_UNKNOWN = "date_unknown"
    VALUE_UNKNOWN = "value_unknown"
    ACTIONS_UNSTATED = "actions_unstated"
    WINDOW_UNSTATED = "window_unstated"
    DELEGATOR_UNCLEAR = "delegator_unclear"


class Act(_Model):
    kind: ActKind
    action: AuthorityAction
    doc_id: str
    signer: str | None = None
    signer_evidence: Evidence | None = None
    printed_role: Role | None = None
    """The role the document prints for the signer, if any."""
    day: date | None = None
    day_evidence: Evidence | None = None
    moment: AwareDatetime | None = None
    """Send or signing time, when known; checked in the delegation's time zone."""
    package_type: PackageType
    value: Decimal | None = None
    value_evidence: Evidence | None = None
    confidence: float = 1.0
    """Lowest extraction confidence of the signer, date and value read for the act."""

    @property
    def evidence(self) -> list[Evidence]:
        return [e for e in (self.signer_evidence, self.day_evidence) if e is not None]


class Path(_Model):
    """One matrix row or delegation weighed against one act."""

    basis: Basis
    doc_id: str
    label: str
    """``matrix row for <name>`` or the delegation's reference."""
    role: Role | None = None
    verdict: Verdict
    reasons: list[str] = Field(default_factory=list[str])
    """Why the path does not authorize the act."""
    unknowns: list[Unknown] = Field(default_factory=list[Unknown])
    unknown_details: list[str] = Field(default_factory=list[str])
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class AuthorityCheck(_Model):
    act: Act
    verdict: Verdict
    role: Role | None = None
    """The role the signer held for the act, when authorized."""
    basis: Basis | None = None
    paths: list[Path] = Field(default_factory=list[Path])
    unknowns: list[Unknown] = Field(default_factory=list[Unknown])
    possible_names: list[str] = Field(default_factory=list[str])
    """Names in the matrix or delegations that match the signer only loosely."""
    detail: str

    @property
    def evidence(self) -> list[Evidence]:
        chosen = [p for p in self.paths if p.verdict is self.verdict] or self.paths
        cited = [*self.act.evidence]
        for path in chosen:
            cited += [e for e in path.evidence if e not in cited]
        return cited


class RoleRequirement(_Model):
    role: Role
    status: RuleStatus
    approved_by: list[str] = Field(default_factory=list[str])
    detail: str
    evidence: list[Evidence] = Field(default_factory=list[Evidence])


class AuthorityResult(_Model):
    """Output of tool 4 for one package as of one moment."""

    project_id: str
    package_id: str
    package_type: PackageType
    owner_furnished: bool
    as_of: AwareDatetime
    matrix_present: bool
    checks: list[AuthorityCheck] = Field(default_factory=list[AuthorityCheck])
    required_roles: list[Role]
    required_roles_evidence: Evidence
    roles: list[RoleRequirement] = Field(default_factory=list[RoleRequirement])
    problems: list[str] = Field(default_factory=list[str])

    @property
    def approvals(self) -> list[AuthorityCheck]:
        return [c for c in self.checks if c.act.kind is ActKind.APPROVAL]

    @property
    def releases(self) -> list[AuthorityCheck]:
        return [c for c in self.checks if c.act.kind is ActKind.RELEASE]

    @property
    def approval_status(self) -> RuleStatus:
        """The approver-authority answer (R6): approvals and required roles only."""
        verdicts = {c.verdict for c in self.approvals}
        statuses = {r.status for r in self.roles}
        if Verdict.NOT_AUTHORIZED in verdicts or RuleStatus.FAIL in statuses:
            return RuleStatus.FAIL
        if not self.approvals or Verdict.UNKNOWN in verdicts or RuleStatus.UNRESOLVED in statuses:
            return RuleStatus.UNRESOLVED
        return RuleStatus.PASS


# --- Names ---------------------------------------------------------------------------

_POST_NOMINALS = re.compile(r",?\s*\b(?:P\.?\s?E\.?|Ph\.?\s?D\.?|S\.?E\.?)\s*$", re.IGNORECASE)
_HONORIFICS = frozenset({"mr", "mrs", "ms", "miss", "dr", "prof", "engr", "er"})


class NameMatch(StrEnum):
    SAME = "same"
    DIFFERENT = "different"
    UNCLEAR = "unclear"


def name_tokens(text: str) -> tuple[str, ...]:
    """Lowercase name words without punctuation, honorifics or post-nominals."""
    cleaned = _POST_NOMINALS.sub("", text.strip())
    words = re.findall(r"[^\W\d_]+", cleaned.lower())
    return tuple(w for w in words if w not in _HONORIFICS)


def compare_names(a: str, b: str) -> NameMatch:
    left, right = name_tokens(a), name_tokens(b)
    if not left or not right:
        return NameMatch.UNCLEAR
    if left == right or sorted(left) == sorted(right):
        return NameMatch.SAME
    shared = set(left) & set(right)
    initials = {w[0] for w in left} & {w[0] for w in right}
    if shared and len(initials) >= min(len(left), len(right)):
        return NameMatch.UNCLEAR
    return NameMatch.DIFFERENT


# --- Actions -------------------------------------------------------------------------

_ACTION_WORDS: tuple[tuple[AuthorityAction, re.Pattern[str]], ...] = (
    (AuthorityAction.APPROVE_SUBMITTAL, re.compile(r"shop\s+drawing|submittal", re.IGNORECASE)),
    (
        AuthorityAction.RELEASE_TO_MANUFACTURE,
        re.compile(r"release\s+(?:to|for)\s+(?:manufactur|fabricat|production)", re.I),
    ),
    (
        AuthorityAction.EARLY_RELEASE,
        re.compile(r"(?:early|partial|risk)\s+(?:or\s+\w+\s+)?release", re.I),
    ),
    (
        AuthorityAction.APPROVE_CHANGE_ORDER,
        re.compile(r"change\s+orders?|(?:purchase\s+order|po)\s+changes?", re.IGNORECASE),
    ),
)


def actions_in_text(text: str) -> frozenset[AuthorityAction]:
    """Actions a scope sentence names, such as "approve shop drawings and submittals"."""
    return frozenset(action for action, pattern in _ACTION_WORDS if pattern.search(text))


def _actions(
    actions: Sequence[AuthorityAction], scope: Grounded[str] | None
) -> frozenset[AuthorityAction] | None:
    if actions:
        return frozenset(actions)
    if scope is not None:
        named = actions_in_text(scope.value)
        return named or None
    return None


# --- Paths ---------------------------------------------------------------------------


class _Weigh:
    """Collects the reasons and unknowns of one path."""

    def __init__(self) -> None:
        self.reasons: list[str] = []
        self.unknowns: list[Unknown] = []
        self.details: list[str] = []
        self.evidence: list[Evidence] = []

    def refuse(self, reason: str, *cited: Evidence | None) -> None:
        self.reasons.append(reason)
        self.cite(*cited)

    def unsure(self, code: Unknown, detail: str) -> None:
        self.unknowns.append(code)
        self.details.append(detail)

    def cite(self, *cited: Evidence | None) -> None:
        self.evidence += [e for e in cited if e is not None and e not in self.evidence]

    @property
    def verdict(self) -> Verdict:
        if self.reasons:
            return Verdict.NOT_AUTHORIZED
        return Verdict.UNKNOWN if self.unknowns else Verdict.AUTHORIZED


_ACTION_TEXT = {
    AuthorityAction.APPROVE_SUBMITTAL: "approve submittals",
    AuthorityAction.RELEASE_TO_MANUFACTURE: "release to manufacture",
    AuthorityAction.EARLY_RELEASE: "authorize an early or partial release",
    AuthorityAction.APPROVE_CHANGE_ORDER: "approve PO changes",
}


def _scope_checks(
    weigh: _Weigh,
    act: Act,
    who: str,
    actions: frozenset[AuthorityAction] | None,
    actions_evidence: Evidence | None,
    package_types: Sequence[PackageType],
    types_evidence: Evidence | None,
    limit: Grounded[Decimal] | None,
) -> None:
    if actions is None:
        weigh.unsure(Unknown.ACTIONS_UNSTATED, f"{who} does not say which actions it allows")
    elif act.action not in actions:
        allowed = ", ".join(sorted(_ACTION_TEXT[a] for a in actions))
        weigh.refuse(
            f"{who} allows only: {allowed}; not {_ACTION_TEXT[act.action]}", actions_evidence
        )
    if package_types and act.package_type not in package_types:
        covered = ", ".join(t.value for t in package_types)
        weigh.refuse(
            f"{who} covers {covered} packages, not {act.package_type.value}", types_evidence
        )
    if limit is not None:
        if act.value is None:
            weigh.unsure(
                Unknown.VALUE_UNKNOWN,
                f"{who} has a value limit of {limit.value:,.0f}, but the order value is unknown",
            )
        elif act.value > limit.value:
            weigh.refuse(
                f"{who} is limited to {limit.value:,.0f}, below the order value {act.value:,.0f}",
                limit.evidence,
                act.value_evidence,
            )
        else:
            weigh.cite(limit.evidence, act.value_evidence)


def _row_path(act: Act, row: AuthorityEntry) -> Path:
    weigh = _Weigh()
    who = f"the matrix row for {row.person_name.value}"
    weigh.cite(row.person_name.evidence, row.role.evidence)
    _scope_checks(
        weigh,
        act,
        who,
        _actions(row.actions, row.scope),
        row.actions_evidence or (row.scope.evidence if row.scope else None),
        row.package_types,
        row.package_types_evidence,
        row.value_limit,
    )
    if act.day is None:
        weigh.unsure(Unknown.DATE_UNKNOWN, "the signing date could not be read")
    else:
        start, end = row.effective_date, row.end_date
        if start is not None and act.day < start.value:
            weigh.refuse(f"{who} is in force only from {start.value}", start.evidence)
        if end is not None and act.day > end.value:
            weigh.refuse(f"{who} ended on {end.value}", end.evidence)
    return Path(
        basis=Basis.MATRIX,
        doc_id=row.doc_id,
        label=f"matrix row for {row.person_name.value}",
        role=row.role.value,
        verdict=weigh.verdict,
        reasons=weigh.reasons,
        unknowns=weigh.unknowns,
        unknown_details=weigh.details,
        evidence=weigh.evidence,
    )


def _local_day(act: Act, zone_name: str | None, policy: Policy) -> date | None:
    if act.moment is None:
        return act.day
    try:
        zone = ZoneInfo(zone_name) if zone_name else policy.zone
    except (ZoneInfoNotFoundError, ValueError):
        zone = policy.zone
    return act.moment.astimezone(zone).date()


def _days(n: int) -> str:
    return f"{n} day" if n == 1 else f"{n} days"


def _delegation_path(
    act: Act, delegation: Delegation, matrix: Sequence[AuthorityEntry], policy: Policy
) -> Path:
    weigh = _Weigh()
    name = delegation.reference.value if delegation.reference else delegation.doc_id
    who = f"delegation {name}"
    weigh.cite(delegation.to_person.evidence, delegation.from_person.evidence)
    _scope_checks(
        weigh,
        act,
        who,
        _actions(delegation.actions, delegation.scope),
        delegation.actions_evidence or (delegation.scope.evidence if delegation.scope else None),
        delegation.package_types,
        delegation.package_types_evidence,
        delegation.value_limit,
    )
    day = _local_day(act, delegation.timezone, policy)
    start, end = delegation.start_date, delegation.end_date
    if day is None:
        weigh.unsure(Unknown.DATE_UNKNOWN, "the signing date could not be read")
    elif start is None or end is None:
        weigh.unsure(Unknown.WINDOW_UNSTATED, f"{who} does not state when it starts and ends")
    elif day < start.value:
        weigh.refuse(
            f"{who} starts on {start.value}, {_days((start.value - day).days)} after the "
            f"signature on {day}",
            start.evidence,
            act.day_evidence,
        )
    elif day > end.value:
        weigh.refuse(
            f"{who} ended on {end.value}, {_days((day - end.value).days)} before the "
            f"signature on {day}",
            end.evidence,
            act.day_evidence,
        )
    else:
        weigh.cite(start.evidence, end.evidence)
    role = delegation.role.value if delegation.role else None
    _delegator_checks(weigh, act, delegation, role, matrix)
    return Path(
        basis=Basis.DELEGATION,
        doc_id=delegation.doc_id,
        label=f"delegation {name} from {delegation.from_person.value}",
        role=role,
        verdict=weigh.verdict,
        reasons=weigh.reasons,
        unknowns=weigh.unknowns,
        unknown_details=weigh.details,
        evidence=weigh.evidence,
    )


def _delegator_checks(
    weigh: _Weigh,
    act: Act,
    delegation: Delegation,
    role: Role | None,
    matrix: Sequence[AuthorityEntry],
) -> None:
    delegator = delegation.from_person.value
    rows = [
        r
        for r in matrix
        if compare_names(r.person_name.value, delegator) is NameMatch.SAME
        and (role is None or r.role.value is role)
    ]
    own = [_row_path(act, r) for r in rows]
    if any(p.verdict is Verdict.AUTHORIZED for p in own):
        return
    if any(p.verdict is Verdict.UNKNOWN for p in own) or (
        not rows
        and any(compare_names(r.person_name.value, delegator) is NameMatch.UNCLEAR for r in matrix)
    ):
        weigh.unsure(
            Unknown.DELEGATOR_UNCLEAR,
            f"whether {delegator} held this authority to delegate could not be confirmed",
        )
        return
    held = "; ".join(r for p in own for r in p.reasons)
    weigh.refuse(
        f"the delegator {delegator} has no matrix authority for this act"
        + (f" ({held})" if held else ""),
        delegation.from_person.evidence,
    )


# --- Checking one act ----------------------------------------------------------------


def _people(names: Iterable[tuple[str, int]], signer: str) -> tuple[list[int], list[int]]:
    same: list[int] = []
    unclear: list[int] = []
    for name, index in names:
        match compare_names(name, signer):
            case NameMatch.SAME:
                same.append(index)
            case NameMatch.UNCLEAR:
                unclear.append(index)
            case NameMatch.DIFFERENT:
                pass
    return same, unclear


def check_act(act: Act, records: PackageRecords, policy: Policy) -> AuthorityCheck:
    """Whether ``act``'s signer was authorized, through the matrix or a delegation."""
    matrix = records.authority_entries
    if act.signer is None:
        return AuthorityCheck(
            act=act,
            verdict=Verdict.UNKNOWN,
            unknowns=[Unknown.SIGNER_UNREADABLE],
            detail=f"the signer of {act.doc_id} could not be read",
        )
    if not matrix:
        return AuthorityCheck(
            act=act,
            verdict=Verdict.UNKNOWN,
            unknowns=[Unknown.NO_MATRIX],
            detail=f"no authority matrix is on file, so {act.signer}'s authority cannot be checked",
        )
    rows_same, rows_unclear = _people(
        ((r.person_name.value, i) for i, r in enumerate(matrix)), act.signer
    )
    delegations = records.delegations
    dels_same, dels_unclear = _people(
        ((d.to_person.value, i) for i, d in enumerate(delegations)), act.signer
    )
    paths = [_row_path(act, matrix[i]) for i in rows_same]
    paths += [_delegation_path(act, delegations[i], matrix, policy) for i in dels_same]
    authorized = [p for p in paths if p.verdict is Verdict.AUTHORIZED]
    if authorized:
        chosen = next((p for p in authorized if p.basis is Basis.MATRIX), authorized[0])
        printed = (
            f" (the document prints {act.printed_role.value.replace('_', ' ')})"
            if act.printed_role is not None and act.printed_role is not chosen.role
            else ""
        )
        role = chosen.role.value.replace("_", " ") if chosen.role else "an unstated role"
        return AuthorityCheck(
            act=act,
            verdict=Verdict.AUTHORIZED,
            role=chosen.role,
            basis=chosen.basis,
            paths=paths,
            detail=f"{act.signer} was authorized to {_ACTION_TEXT[act.action]} on "
            f"{act.day} as {role} through the {chosen.label}{printed}",
        )
    unclear_names = [matrix[i].person_name.value for i in rows_unclear]
    unclear_names += [delegations[i].to_person.value for i in dels_unclear]
    unknowns = [u for p in paths for u in p.unknowns]
    details = [d for p in paths for d in p.unknown_details]
    if unclear_names:
        unknowns.append(Unknown.IDENTITY_UNCLEAR)
        details.append(
            f"{act.signer!r} may be " + " or ".join(repr(n) for n in dict.fromkeys(unclear_names))
        )
    if unknowns:
        return AuthorityCheck(
            act=act,
            verdict=Verdict.UNKNOWN,
            paths=paths,
            unknowns=list(dict.fromkeys(unknowns)),
            possible_names=list(dict.fromkeys(unclear_names)),
            detail=f"{act.signer}'s authority"
            + (f" on {act.day}" if act.day is not None else "")
            + " could not be confirmed: "
            + "; ".join(details),
        )
    if not paths:
        reason = "is not in the authority matrix and no delegation names them"
    else:
        reason = "was not authorized: " + "; ".join(r for p in paths for r in p.reasons)
    return AuthorityCheck(
        act=act,
        verdict=Verdict.NOT_AUTHORIZED,
        paths=paths,
        detail=f"{act.signer} {reason}",
    )


# --- Tool 4 --------------------------------------------------------------------------


def _order_value(controlling: ControllingRecords) -> Grounded[Decimal] | None:
    for revision in (controlling.po.controlling, controlling.po.latest):
        if revision is not None and revision.total_value is not None:
            return revision.total_value
    return None


def _confidence(*values: float | None) -> float:
    return min((v for v in values if v is not None), default=1.0)


def _approval_act(stamp: Stamp, records: PackageRecords, value: Grounded[Decimal] | None) -> Act:
    return Act(
        confidence=_confidence(
            stamp.reviewer_name.confidence if stamp.reviewer_name else None,
            stamp.stamp_date.confidence if stamp.stamp_date else None,
            value.confidence if value else None,
        ),
        kind=ActKind.APPROVAL,
        action=AuthorityAction.APPROVE_SUBMITTAL,
        doc_id=stamp.doc_id,
        signer=stamp.reviewer_name.value if stamp.reviewer_name else None,
        signer_evidence=stamp.reviewer_name.evidence if stamp.reviewer_name else None,
        printed_role=stamp.reviewer_role.value if stamp.reviewer_role else None,
        day=stamp.stamp_date.value if stamp.stamp_date else None,
        day_evidence=stamp.stamp_date.evidence if stamp.stamp_date else None,
        package_type=records.package_type,
        value=value.value if value else None,
        value_evidence=value.evidence if value else None,
    )


def _release_act(
    release: ReleaseAuthorization,
    records: PackageRecords,
    value: Grounded[Decimal] | None,
    policy: Policy,
) -> Act:
    moment = release.signed_at.value if release.signed_at else None
    day = release.signed_date.value if release.signed_date else None
    if day is None and moment is not None:
        day = moment.astimezone(policy.zone).date()
    return Act(
        kind=ActKind.RELEASE,
        action=AuthorityAction.EARLY_RELEASE,
        doc_id=release.doc_id,
        signer=release.signer_name.value if release.signer_name else None,
        signer_evidence=release.signer_name.evidence if release.signer_name else None,
        printed_role=release.signer_role.value if release.signer_role else None,
        day=day,
        day_evidence=(
            release.signed_date.evidence
            if release.signed_date
            else release.signed_at.evidence
            if release.signed_at
            else None
        ),
        moment=moment,
        confidence=_confidence(
            release.signer_name.confidence if release.signer_name else None,
            release.signed_date.confidence if release.signed_date else None,
            release.signed_at.confidence if release.signed_at else None,
            value.confidence if value else None,
        ),
        package_type=records.package_type,
        value=value.value if value else None,
        value_evidence=value.evidence if value else None,
    )


def _for_package(release: ReleaseAuthorization, package_id: str) -> bool:
    if release.package_tag is None:
        return True
    return " ".join(release.package_tag.value.upper().split()) == package_id.upper()


def _required_roles(records: PackageRecords, policy: Policy) -> tuple[list[Role], Evidence]:
    approval = policy.approvals
    roles = approval.roles_for(records.package_type, records.owner_furnished)
    if records.owner_furnished:
        path = "approvals.required_roles_ofci"
    elif records.package_type in approval.required_roles_by_type:
        path = f"approvals.required_roles_by_type.{records.package_type.value}"
    else:
        path = "approvals.required_roles"
    quote = f"{path}: [" + ", ".join(r.value for r in roles) + "]"
    return roles, policy.cite(path, quote)


def _role_requirements(
    roles: Sequence[Role], cited: Evidence, approvals: Sequence[AuthorityCheck]
) -> list[RoleRequirement]:
    requirements: list[RoleRequirement] = []
    for role in roles:
        words = role.value.replace("_", " ")
        by = [c for c in approvals if c.verdict is Verdict.AUTHORIZED and c.role is role]
        if by:
            requirements.append(
                RoleRequirement(
                    role=role,
                    status=RuleStatus.PASS,
                    approved_by=[c.act.signer or c.act.doc_id for c in by],
                    detail=f"approved by the {words}: "
                    + ", ".join(f"{c.act.signer} on {c.act.day}" for c in by),
                    evidence=[cited, *[e for c in by for e in c.evidence]],
                )
            )
        elif any(c.verdict is Verdict.UNKNOWN for c in approvals):
            requirements.append(
                RoleRequirement(
                    role=role,
                    status=RuleStatus.UNRESOLVED,
                    detail=f"an approval by the {words} is required, and an approval on file "
                    "could not be confirmed",
                    evidence=[cited],
                )
            )
        else:
            requirements.append(
                RoleRequirement(
                    role=role,
                    status=RuleStatus.FAIL,
                    detail=f"an approval by the {words} is required, and none on file was "
                    "made with that authority",
                    evidence=[cited],
                )
            )
    return requirements


def check_authority(
    records: PackageRecords, controlling: ControllingRecords, policy: Policy
) -> AuthorityResult:
    """Tool 4 for one package: every approval and release signer, and required roles."""
    value = _order_value(controlling)
    problems: list[str] = []
    stamps = controlling.submittal.stamps
    if controlling.submittal.reviewed is None:
        problems.append("no submittal revision has a review stamp, so there is no approval")
    acts = [_approval_act(s, records, value) for s in stamps]
    acts += [
        _release_act(r, records, value, policy)
        for r in records.release_authorizations
        if _for_package(r, records.package_id)
    ]
    checks = [check_act(act, records, policy) for act in acts]
    roles, cited = _required_roles(records, policy)
    approvals = [c for c in checks if c.act.kind is ActKind.APPROVAL]
    return AuthorityResult(
        project_id=records.project_id,
        package_id=records.package_id,
        package_type=records.package_type,
        owner_furnished=records.owner_furnished,
        as_of=records.as_of,
        matrix_present=bool(records.authority_entries),
        checks=checks,
        required_roles=roles,
        required_roles_evidence=cited,
        roles=_role_requirements(roles, cited, approvals) if approvals else [],
        problems=problems,
    )


# --- Envelope -------------------------------------------------------------------------

_FINDING_STATUS = {
    Verdict.AUTHORIZED: RuleStatus.PASS,
    Verdict.NOT_AUTHORIZED: RuleStatus.FAIL,
    Verdict.UNKNOWN: RuleStatus.UNRESOLVED,
}

_UNKNOWN_HANDOFF: dict[Unknown, tuple[Role, str]] = {
    Unknown.NO_MATRIX: (Role.PROJECT_MANAGER, "the approval authority matrix in force then"),
    Unknown.SIGNER_UNREADABLE: (
        Role.DOCUMENT_CONTROLLER,
        "a legible copy that shows who signed",
    ),
    Unknown.IDENTITY_UNCLEAR: (
        Role.DOCUMENT_CONTROLLER,
        "confirmation of who signed, by full name as listed in the authority matrix",
    ),
    Unknown.DATE_UNKNOWN: (Role.DOCUMENT_CONTROLLER, "a copy that shows the signing date"),
    Unknown.VALUE_UNKNOWN: (Role.BUYER, "the total value of the controlling purchase order"),
    Unknown.ACTIONS_UNSTATED: (
        Role.PROJECT_MANAGER,
        "the matrix columns or delegation wording that say which actions are allowed",
    ),
    Unknown.WINDOW_UNSTATED: (Role.PROJECT_MANAGER, "the delegation's start and end dates"),
    Unknown.DELEGATOR_UNCLEAR: (
        Role.PROJECT_MANAGER,
        "the authority matrix row that gives the delegator this authority",
    ),
}


def _rule_for(check: AuthorityCheck) -> str:
    return {ActKind.APPROVAL: "R6", ActKind.RELEASE: "R9", ActKind.NOTE_CLOSURE: "R4"}[
        check.act.kind
    ]


def _findings(result: AuthorityResult) -> list[Finding]:
    findings = [
        Finding(
            rule=f"authority.{c.act.kind.value}.{c.act.doc_id}",
            status=_FINDING_STATUS[c.verdict],
            code=f"authority.{c.unknowns[0].value if c.unknowns else c.verdict.value}",
            detail=c.detail,
            evidence=c.evidence,
        )
        for c in result.checks
    ]
    findings += [
        Finding(
            rule=f"authority.role.{r.role.value}",
            status=r.status,
            code=f"authority.required_role.{r.status.value}",
            detail=r.detail,
            evidence=r.evidence,
        )
        for r in result.roles
    ]
    if not result.approvals:
        findings.append(
            Finding(
                rule="authority.approval",
                status=RuleStatus.UNRESOLVED,
                code="authority.no_approval",
                detail="; ".join(result.problems) or "no approval of the submittal is on file",
            )
        )
    return findings


def _handoff(check: AuthorityCheck) -> Handoff:
    act = check.act
    when = f" on {act.day}" if act.day else ""
    if check.verdict is Verdict.NOT_AUTHORIZED:
        if act.kind is ActKind.APPROVAL:
            return Handoff(
                role=Role.ENGINEER_OF_RECORD,
                reason=check.detail,
                evidence_needed=f"a review stamp signed by a person the authority matrix "
                f"allows to approve {act.package_type.value} submittals, or a delegation "
                f"in force{when} that covers this package",
                rule="R6",
            )
        return Handoff(
            role=Role.OWNER_REPRESENTATIVE,
            reason=check.detail,
            evidence_needed=f"a release authorization signed by a person with early release "
            f"authority for {act.package_type.value} packages{when}",
            rule="R9",
        )
    first = check.unknowns[0] if check.unknowns else Unknown.SIGNER_UNREADABLE
    role, needed = _UNKNOWN_HANDOFF[first]
    question = None
    if first is Unknown.IDENTITY_UNCLEAR and check.possible_names:
        names = " or ".join(repr(n) for n in check.possible_names)
        question = f"Is {act.signer!r}, who signed {act.doc_id}, the same person as {names}?"
    return Handoff(
        role=role,
        reason=check.detail,
        evidence_needed=f"{needed} ({act.doc_id})",
        question=question,
        rule=_rule_for(check),
    )


def _handoffs(result: AuthorityResult) -> list[Handoff]:
    handoffs = [_handoff(c) for c in result.checks if c.verdict is not Verdict.AUTHORIZED]
    handoffs += [
        Handoff(
            role=r.role,
            reason=r.detail,
            evidence_needed=f"an approval of the submittal by the "
            f"{r.role.value.replace('_', ' ')}, made with authority from the matrix or a "
            "valid delegation",
            rule="R6",
        )
        for r in result.roles
        if r.status is RuleStatus.FAIL
    ]
    if not result.approvals:
        handoffs.append(
            Handoff(
                role=Role.DOCUMENT_CONTROLLER,
                reason="; ".join(result.problems) or "no approval of the submittal is on file",
                evidence_needed="the stamped submittal and its transmittal",
                rule="R6",
            )
        )
    return handoffs


def authority_envelope(result: AuthorityResult, *, run_id: str, synthetic_data: bool) -> Envelope:
    """Tool 4's ``releasegate/1.0`` envelope.

    ``ok`` when every signature is decided, whether authorized or not, and the required
    roles are decided; ``needs_human`` when anything could not be confirmed.
    """
    findings = _findings(result)
    handoffs = _handoffs(result)
    decided = not any(f.status is RuleStatus.UNRESOLVED for f in findings)
    failing = [f for f in findings if f.status is RuleStatus.FAIL]
    if not decided:
        summary = "Approver authority needs a person: " + "; ".join(
            f.detail for f in findings if f.status is RuleStatus.UNRESOLVED
        )
    elif failing:
        summary = "Not authorized: " + "; ".join(f.detail for f in failing)
    else:
        summary = "Every signature was authorized on its date: " + "; ".join(
            c.detail for c in result.checks
        )
    return Envelope(
        tool=ToolName.CHECK_AUTHORITY,
        run_id=run_id,
        as_of=result.as_of,
        project_id=result.project_id,
        package_id=result.package_id,
        synthetic_data=synthetic_data,
        status=EnvelopeStatus.OK if decided else EnvelopeStatus.NEEDS_HUMAN,
        confidence=min((c.act.confidence for c in result.checks), default=0.0) if decided else 0.0,
        confidence_basis=["deterministic_rules", "grounding_floor"] if decided else ["abstained"],
        summary=summary,
        findings=findings,
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result=result.model_dump(mode="json"),
    )


__all__ = [
    "Act",
    "ActKind",
    "AuthorityCheck",
    "AuthorityResult",
    "Basis",
    "NameMatch",
    "Path",
    "RoleRequirement",
    "Unknown",
    "Verdict",
    "actions_in_text",
    "authority_envelope",
    "check_act",
    "check_authority",
    "compare_names",
    "name_tokens",
]
