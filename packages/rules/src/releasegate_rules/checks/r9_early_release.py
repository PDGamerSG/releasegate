"""R9: the early or partial release exception (SPEC §4.10, §6).

A written authorization from an authorized party lets a package release part of its
scope before every other rule passes. It must name the package, state its scope exactly
(for example "sections 1-2 only"), and be in force as of ``as_of``.

**Which authorizations.** Every written release authorization on file for the package
that was signed on or before ``as_of``. One that names another package is not this
package's. Each authorization gives its own results, with its ``doc_id`` as subject.

**Codes the readiness aggregator relies on.**
- ``R9.not_requested`` (pass): no authorization is on file. Cites the policy line
  ``early_release.allowed``. R9 then has no effect on the verdict.
- ``R9.partial_release`` (pass): the authorization is valid. ``inputs["scope"]`` is the
  scope as printed, and ``inputs["sections"]`` the released section numbers, such as
  ``"1,2"``, or ``""`` when the scope names components. The aggregator turns it into
  ``ready_partial`` at best, never ``ready``. :func:`released_scope` reads them back.

**Fails** (``R9.not_allowed``, ``R9.signer_not_authorized``, ``R9.role_not_permitted``,
``R9.expired``, ``R9.not_yet_valid``, ``R9.out_of_scope``) when the policy does not
allow early release; when tool 4 finds the signer had no early release authority on the
signing date, through the matrix or a delegation; when the role the signer held is not
one the policy's ``early_release.authorized_roles`` lists; when the window ended before
``as_of`` or starts after it; or when the released sections are not in the order.

**Unresolved** (``R9.scope_ambiguous``, ``R9.package_unclear``,
``R9.signer_authority_unknown``, ``R9.signer_role_unknown``, ``R9.window_unstated``,
``R9.low_confidence``, ``R9.authority_unchecked``) when the scope wording is not exact;
when the authorization names no package; when tool 4 cannot confirm the signer; when the
end date is not stated; or when a deciding value was read below the OCR threshold.

**Exact scope.** Section numbers the extractor read from the scope (``sections``) are
exact. Without them, the scope text must name something specific (numbered sections, or
a component such as "power modules and battery cabinets"). Either way it must contain no
hedging word such as "as needed", "some", "etc." or "or". Wording that only says
"partial release", names the package as a whole, counts sections without numbering them
("two sections") or points elsewhere ("the items listed below") is not exact.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from releasegate_core.catalog import CatalogError, load_catalog
from releasegate_core.enums import Role, RuleId, ToolName
from releasegate_core.evidence import Evidence
from releasegate_core.records import ReleaseAuthorization
from releasegate_rules.authority import (
    AuthorityCheck,
    AuthorityResult,
    Unknown,
    Verdict,
    check_authority,
)
from releasegate_rules.checks.inputs import controlling_records, low_confidence
from releasegate_rules.context import RuleContext
from releasegate_rules.result import HandoffHint, NonEmptyEvidence, RuleResult
from releasegate_rules.rule import Rule
from releasegate_rules.values import read_value

_ALLOWED = "early_release.allowed"
_ROLES = "early_release.authorized_roles"
_SECTIONS = "number_of_sections"

_HEDGES = re.compile(
    r"\b(?:as\s+(?:needed|required|necessary|appropriate|applicable)"
    r"|if\s+(?:needed|possible|required|necessary)|where\s+possible"
    r"|etc|and\s+so\s+on|and\s+others?|among\s+others|such\s+as|e\.?\s?g|for\s+example"
    r"|including|similar|some|certain|various|several|a\s+few|most|majority"
    r"|parts?\s+of|portions?|remaining|rest\s+of|balance\s+of"
    r"|tbd|tbc|to\s+be\s+(?:determined|confirmed|agreed|advised)"
    r"|approx(?:imately)?|about|around|roughly|up\s+to|any|anything|whatever"
    r"|what\s+you\s+can|long[\s-]+lead|might|possibly|perhaps|probably|or)\b"
    r"|\?|\band\s*/\s*or\b",
    re.IGNORECASE,
)
"""Words that leave a scope open: "sections as needed", "breakers etc.", "1 or 2"."""

_GENERIC = frozenset(
    """a an the of for to on in at by with and only is are be this that these those it its
    we you your our please hereby release released releases releasing early partial
    partially proceed proceeding go ahead ok okay approve approved approval authorize
    authorized authorise authorised authorization authorisation manufacture manufacturing
    fabrication fabricate production produce start begin work scope package packages
    equipment item items order po now section sections lineup unit units component
    components material materials following listed attached below above noted described
    discussed agreed requested""".split()  # noqa: SIM905
)
"""Words that name nothing specific, so a scope made only of them is not exact."""

_SECTION_WORD = re.compile(r"\bsections?\b", re.IGNORECASE)
_NUMBERED_SECTION = re.compile(r"\bsections?\s+(?:nos?\.?\s*)?\d", re.IGNORECASE)

_UNKNOWN_ROLE: dict[Unknown, tuple[Role, str]] = {
    Unknown.NO_MATRIX: (Role.PROJECT_MANAGER, "The approval authority matrix in force then."),
    Unknown.SIGNER_UNREADABLE: (Role.DOCUMENT_CONTROLLER, "A legible copy showing who signed."),
    Unknown.IDENTITY_UNCLEAR: (
        Role.DOCUMENT_CONTROLLER,
        "Confirmation of who signed, by full name as the authority matrix lists it.",
    ),
    Unknown.DATE_UNKNOWN: (Role.DOCUMENT_CONTROLLER, "A copy showing the signing date."),
    Unknown.VALUE_UNKNOWN: (Role.BUYER, "The total value of the controlling purchase order."),
    Unknown.ACTIONS_UNSTATED: (
        Role.PROJECT_MANAGER,
        "The matrix columns or delegation wording that say which actions are allowed.",
    ),
    Unknown.WINDOW_UNSTATED: (Role.PROJECT_MANAGER, "The delegation's start and end dates."),
    Unknown.DELEGATOR_UNCLEAR: (
        Role.PROJECT_MANAGER,
        "The authority matrix row that gives the delegator early release authority.",
    ),
}


def _tag(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _cite(first: Evidence, *groups: Iterable[Evidence | None]) -> NonEmptyEvidence:
    """``first`` and then every other citation once, in order."""
    rest = [
        e
        for e in dict.fromkeys(e for group in groups for e in group if e is not None)
        if e != first
    ]
    return (first, *rest)


def _known(release: ReleaseAuthorization, ctx: RuleContext) -> bool:
    if release.signed_at is not None:
        return release.signed_at.value <= ctx.as_of
    if release.signed_date is not None:
        return release.signed_date.value <= ctx.as_of_date
    return True


def _hedge(text: str) -> str | None:
    found = _HEDGES.search(text)
    return found.group(0) if found else None


def _specific(text: str, package_id: str) -> bool:
    named = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", package_id)}
    words = re.findall(r"[a-z0-9]+", text.lower())
    return any(w not in _GENERIC and w not in named for w in words)


def _shown(sections: list[int]) -> str:
    return ",".join(str(s) for s in sorted(set(sections)))


def _authority(ctx: RuleContext) -> AuthorityResult:
    """Tool 4's output, or the same check run on the records in ``ctx``."""
    found = ctx.output(ToolName.CHECK_AUTHORITY, AuthorityResult)
    if found is not None:
        return found
    return check_authority(ctx.records, controlling_records(ctx), ctx.policy)


def _check_for(result: AuthorityResult, release: ReleaseAuthorization) -> AuthorityCheck | None:
    signer = release.signer_name.value if release.signer_name else None
    return next(
        (c for c in result.releases if c.act.doc_id == release.doc_id and c.act.signer == signer),
        None,
    )


class EarlyReleaseException(Rule):
    id = RuleId.R9

    def evaluate(self, ctx: RuleContext) -> list[RuleResult]:
        _, allowed_line = ctx.setting(_ALLOWED)
        package = _tag(ctx.records.package_id)
        releases = [
            r
            for r in ctx.records.release_authorizations
            if _known(r, ctx) and (r.package_tag is None or _tag(r.package_tag.value) == package)
        ]
        if not releases:
            return [
                self.passed(
                    code="R9.not_requested",
                    detail=f"No written early or partial release of {ctx.records.package_id} "
                    f"is on file as of {ctx.as_of_date}, so no exception applies.",
                    evidence=(allowed_line,),
                )
            ]
        if not ctx.policy.early_release.allowed:
            return [self._not_allowed(r, allowed_line, ctx) for r in releases]
        authority = _authority(ctx)
        results: list[RuleResult] = []
        for release in releases:
            results += self._check(release, _check_for(authority, release), ctx)
        return results

    def _not_allowed(
        self, release: ReleaseAuthorization, allowed_line: Evidence, ctx: RuleContext
    ) -> RuleResult:
        return self.failed(
            code="R9.not_allowed",
            detail=f"{release.doc_id} releases {release.scope_text.value!r} early, but the "
            "project policy does not allow early or partial release.",
            evidence=(release.scope_text.evidence, allowed_line),
            subject=release.doc_id,
            inputs=self._inputs(release),
            handoff=HandoffHint(
                role=Role.ENGINEER_OF_RECORD,
                reason="The project policy does not allow early or partial release.",
                evidence_needed=f"An approval of the submittal for {ctx.records.package_id}.",
            ),
        )

    def _inputs(self, release: ReleaseAuthorization) -> dict[str, str]:
        return {
            "scope": release.scope_text.value,
            "sections": _shown(release.sections) if release.sections else "",
        }

    def _check(
        self, release: ReleaseAuthorization, check: AuthorityCheck | None, ctx: RuleContext
    ) -> list[RuleResult]:
        inputs = self._inputs(release)
        problems = self._package(release, inputs, ctx)
        problems += self._signer(release, check, inputs, ctx)
        problems += self._window(release, inputs, ctx)
        problems += self._scope(release, inputs, ctx)
        if problems:
            return problems
        assert check is not None  # a missing check is reported as a problem above
        _, roles_line = ctx.setting(_ROLES)
        until = release.valid_until
        detail = (
            f"{check.act.signer} released {release.scope_text.value!r} of "
            f"{ctx.records.package_id} on {check.act.day}"
            + (f", in force through {until.value}" if until else "")
            + f"; {check.detail}. Only this scope may release, never the whole package."
        )
        return [
            self.passed(
                code="R9.partial_release",
                detail=detail,
                evidence=_cite(
                    release.scope_text.evidence,
                    [release.package_tag.evidence if release.package_tag else None],
                    [release.valid_from.evidence if release.valid_from else None],
                    [until.evidence if until else None],
                    check.evidence,
                    [roles_line],
                ),
                subject=release.doc_id,
                inputs={
                    **inputs,
                    "signer": check.act.signer or "",
                    "signed": check.act.day.isoformat() if check.act.day else "",
                    "valid_until": until.value.isoformat() if until else "",
                },
            )
        ]

    def _shaky(
        self,
        release: ReleaseAuthorization,
        what: str,
        confidence: float,
        cited: Iterable[Evidence],
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> RuleResult:
        return self.unresolved(
            code="R9.low_confidence",
            detail=f"The {what} of {release.doc_id} was read with confidence "
            f"{confidence:.2f}, below the policy threshold "
            f"{ctx.policy.confidence.min_ocr_confidence:.2f}.",
            evidence=cited,
            subject=release.doc_id,
            inputs=inputs,
            handoff=HandoffHint(
                role=Role.DOCUMENT_CONTROLLER,
                reason=f"The {what} of the release authorization could not be read reliably.",
                evidence_needed=f"A legible copy or the original of {release.doc_id}.",
            ),
        )

    def _package(
        self, release: ReleaseAuthorization, inputs: dict[str, str], ctx: RuleContext
    ) -> list[RuleResult]:
        tag = release.package_tag
        if tag is None:
            return [
                self.unresolved(
                    code="R9.package_unclear",
                    detail=f"{release.doc_id} releases {release.scope_text.value!r} but does "
                    "not name the package it releases.",
                    evidence=(release.scope_text.evidence,),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=ctx.policy.early_release.authorized_roles[0],
                        reason="The release authorization does not name its package.",
                        evidence_needed=f"A release authorization that names "
                        f"{ctx.records.package_id}.",
                        question=f"Does {release.doc_id} release {ctx.records.package_id}?",
                    ),
                )
            ]
        if low_confidence(tag.confidence, ctx):
            return [
                self._shaky(release, "package tag", tag.confidence, [tag.evidence], inputs, ctx)
            ]
        return []

    def _signer(
        self,
        release: ReleaseAuthorization,
        check: AuthorityCheck | None,
        inputs: dict[str, str],
        ctx: RuleContext,
    ) -> list[RuleResult]:
        scope = release.scope_text.evidence
        if check is None:
            return [
                self.unresolved(
                    code="R9.authority_unchecked",
                    detail=f"The approver authority check has no result for {release.doc_id}, "
                    "so its signer's authority is not confirmed.",
                    evidence=(scope,),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.DOCUMENT_CONTROLLER,
                        reason="The signer of the release authorization was not checked.",
                        evidence_needed=f"Confirmation that {release.doc_id} is a release of "
                        f"{ctx.records.package_id}, with its signer and signing date legible.",
                    ),
                )
            ]
        act = check.act
        when = f" on {act.day}" if act.day else ""
        if check.verdict is Verdict.NOT_AUTHORIZED:
            return [
                self.failed(
                    code="R9.signer_not_authorized",
                    detail=f"The release in {release.doc_id} has no valid signer: {check.detail}.",
                    evidence=_cite(scope, check.evidence),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=ctx.policy.early_release.authorized_roles[0],
                        reason=check.detail,
                        evidence_needed=f"A release authorization signed by a person with early "
                        f"release authority for {act.package_type.value} packages{when}.",
                    ),
                )
            ]
        if check.verdict is Verdict.UNKNOWN:
            first = check.unknowns[0] if check.unknowns else Unknown.SIGNER_UNREADABLE
            role, needed = _UNKNOWN_ROLE[first]
            question = (
                f"Is {act.signer!r} the same person as "
                + " or ".join(repr(n) for n in check.possible_names)
                + "?"
                if first is Unknown.IDENTITY_UNCLEAR and check.possible_names
                else None
            )
            return [
                self.unresolved(
                    code="R9.signer_authority_unknown",
                    detail=f"For the release in {release.doc_id}, {check.detail}.",
                    evidence=_cite(scope, check.evidence),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=role,
                        reason=check.detail,
                        evidence_needed=f"{needed[:-1]} ({release.doc_id}).",
                        question=question,
                    ),
                )
            ]
        if low_confidence(act.confidence, ctx):
            return [
                self._shaky(
                    release,
                    "signer, date or order value",
                    act.confidence,
                    act.evidence,
                    inputs,
                    ctx,
                )
            ]
        permitted = ctx.policy.early_release.authorized_roles
        _, roles_line = ctx.setting(_ROLES)
        if check.role is None:
            return [
                self.unresolved(
                    code="R9.signer_role_unknown",
                    detail=f"{check.detail}, but the role held for it is not stated, so the "
                    "policy's early release roles cannot be checked.",
                    evidence=_cite(scope, check.evidence, [roles_line]),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=Role.PROJECT_MANAGER,
                        reason="The role the signer held for the release is not stated.",
                        evidence_needed="The role of the delegation or matrix row that gave "
                        f"{act.signer} early release authority.",
                    ),
                )
            ]
        if check.role not in permitted:
            held = check.role.value.replace("_", " ")
            allowed = ", ".join(r.value.replace("_", " ") for r in permitted)
            return [
                self.failed(
                    code="R9.role_not_permitted",
                    detail=f"{act.signer} signed {release.doc_id} as {held}, but the project "
                    f"policy lets only {allowed} authorize early release.",
                    evidence=_cite(scope, check.evidence, [roles_line]),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=permitted[0],
                        reason=f"Early release by the {held} is not allowed on this project.",
                        evidence_needed=f"A release authorization signed by the {allowed}.",
                    ),
                )
            ]
        return []

    def _window(
        self, release: ReleaseAuthorization, inputs: dict[str, str], ctx: RuleContext
    ) -> list[RuleResult]:
        start, until = release.valid_from, release.valid_until
        scope = release.scope_text.evidence
        owner = ctx.policy.early_release.authorized_roles[0]
        if until is None:
            return [
                self.unresolved(
                    code="R9.window_unstated",
                    detail=f"{release.doc_id} does not state when the release ends, so it is "
                    "not limited to a date window.",
                    evidence=_cite(scope, [start.evidence if start else None]),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=owner,
                        reason="The release authorization states no end date.",
                        evidence_needed=f"The start and end dates of the release in "
                        f"{release.doc_id}.",
                        question=f"Until when does the release in {release.doc_id} apply?",
                    ),
                )
            ]
        shaky = [d for d in (start, until) if d is not None and low_confidence(d.confidence, ctx)]
        if shaky:
            low = min(d.confidence for d in shaky)
            return [
                self._shaky(
                    release, "release window", low, [d.evidence for d in shaky], inputs, ctx
                )
            ]
        today = ctx.as_of_date
        results: list[RuleResult] = []
        if until.value < today:
            results.append(
                self.failed(
                    code="R9.expired",
                    detail=f"The release in {release.doc_id} ended on {until.value}, before "
                    f"{today}.",
                    evidence=(until.evidence, scope),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=owner,
                        reason=f"The early release ended on {until.value}.",
                        evidence_needed=f"A release authorization in force on {today}, or an "
                        "approval of the submittal.",
                    ),
                )
            )
        if start is not None and start.value > today:
            results.append(
                self.failed(
                    code="R9.not_yet_valid",
                    detail=f"The release in {release.doc_id} starts on {start.value}, after "
                    f"{today}.",
                    evidence=(start.evidence, scope),
                    subject=release.doc_id,
                    inputs=inputs,
                    handoff=HandoffHint(
                        role=owner,
                        reason=f"The early release is not in force until {start.value}.",
                        evidence_needed=f"A release authorization in force on {today}.",
                    ),
                )
            )
        return results

    def _scope(
        self, release: ReleaseAuthorization, inputs: dict[str, str], ctx: RuleContext
    ) -> list[RuleResult]:
        text = release.scope_text
        if low_confidence(text.confidence, ctx):
            return [self._shaky(release, "scope", text.confidence, [text.evidence], inputs, ctx)]
        sections = release.sections
        hedge = _hedge(text.value)
        if hedge is not None:
            why = f"its wording {hedge!r} leaves the scope open"
        elif sections is not None and (not sections or min(sections) < 1):
            why = "it names no valid section number"
        elif (
            sections is None
            and _SECTION_WORD.search(text.value)
            and not _NUMBERED_SECTION.search(text.value)
        ):
            why = "it names sections without their numbers"
        elif sections is None and not _specific(text.value, ctx.records.package_id):
            why = "it names no section or component"
        else:
            return self._sections(release, inputs, ctx) if sections else []
        package = ctx.records.package_id
        return [
            self.unresolved(
                code="R9.scope_ambiguous",
                detail=f"{release.doc_id} releases {text.value!r} of {package}, but {why}.",
                evidence=(text.evidence,),
                subject=release.doc_id,
                inputs=inputs,
                handoff=HandoffHint(
                    role=ctx.policy.early_release.authorized_roles[0],
                    reason="The scope of the early release is not stated exactly.",
                    evidence_needed=f"A release authorization that lists the sections or "
                    f"components of {package} it releases.",
                    question=f"Which sections or components of {package} does {release.doc_id} "
                    "release, exactly?",
                ),
            )
        ]

    def _sections(
        self, release: ReleaseAuthorization, inputs: dict[str, str], ctx: RuleContext
    ) -> list[RuleResult]:
        """Released section numbers beyond the order's section count are out of scope."""
        assert release.sections
        controlling = controlling_records(ctx).po
        po = controlling.controlling or controlling.latest
        stated = po.attributes.get(_SECTIONS) if po is not None else None
        if stated is None or low_confidence(stated.confidence, ctx):
            return []
        try:
            spec = load_catalog(ctx.records.package_type).get(_SECTIONS)
        except (CatalogError, KeyError):
            return []
        count = read_value(spec, stated.value).value
        if not isinstance(count, int) or max(release.sections) <= count:
            return []
        extra = _shown([s for s in release.sections if s > count])
        return [
            self.failed(
                code="R9.out_of_scope",
                detail=f"{release.doc_id} releases section {extra} of "
                f"{ctx.records.package_id}, but the order has {count} sections.",
                evidence=(release.scope_text.evidence, stated.evidence),
                subject=release.doc_id,
                inputs=inputs,
                handoff=HandoffHint(
                    role=ctx.policy.early_release.authorized_roles[0],
                    reason="The release names sections the order does not contain.",
                    evidence_needed=f"A release authorization naming sections of "
                    f"{ctx.records.package_id} that the order contains.",
                ),
            )
        ]


def released_scope(result: RuleResult) -> tuple[str, list[int]] | None:
    """The scope and sections of an ``R9.partial_release`` result, or ``None``."""
    if result.code != "R9.partial_release":
        return None
    sections = result.inputs.get("sections", "")
    return result.inputs.get("scope", ""), [int(s) for s in sections.split(",") if s]
