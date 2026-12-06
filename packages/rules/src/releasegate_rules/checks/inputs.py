"""Specialist outputs as the rules read them.

A rule reads the output of tools 2 to 5 from the context when the orchestrator has run
them. When it has not, the rule computes the output itself: tools 2 to 5 are
deterministic and read only the records and the policy already in the context, so the
answer is the same.

An output must describe the package and the moment the context describes. One for
another package, project or ``as_of`` raises :class:`StaleOutputError`, and one of the
wrong type raises ``TypeError`` (:meth:`RuleContext.output`). Either way the registry
records the rule as ``unresolved``, never ``pass``.
"""

from __future__ import annotations

from releasegate_core.enums import Role, ToolName
from releasegate_rules.authority import AuthorityCheck, AuthorityResult, Unknown, check_authority
from releasegate_rules.configuration import ConfigurationMatch, match_configuration
from releasegate_rules.context import RuleContext
from releasegate_rules.controlling import ControllingRecords, resolve_controlling_records
from releasegate_rules.notes import NotesResult, track_review_notes
from releasegate_rules.result import HandoffHint


class StaleOutputError(ValueError):
    """A specialist output describes another package, project or moment."""


def _current[T: ControllingRecords | ConfigurationMatch | AuthorityResult | NotesResult](
    tool: ToolName, found: T, ctx: RuleContext
) -> T:
    records = ctx.records
    if (
        found.project_id != records.project_id
        or found.package_id != records.package_id
        or found.as_of != records.as_of
    ):
        raise StaleOutputError(
            f"{tool.value} output describes {found.project_id}/{found.package_id} as of "
            f"{found.as_of.isoformat()}, not {records.project_id}/{records.package_id} as of "
            f"{records.as_of.isoformat()}"
        )
    return found


def controlling_records(ctx: RuleContext) -> ControllingRecords:
    """Tool 2's output for the package in ``ctx``."""
    tool = ToolName.RESOLVE_CONTROLLING_RECORDS
    found = ctx.output(tool, ControllingRecords)
    if found is None:
        return resolve_controlling_records(ctx.records, ctx.policy)
    return _current(tool, found, ctx)


def configuration_match(ctx: RuleContext) -> ConfigurationMatch:
    """Tool 3's output for the package in ``ctx``."""
    tool = ToolName.MATCH_CONFIGURATION
    found = ctx.output(tool, ConfigurationMatch)
    if found is None:
        return match_configuration(ctx.records, controlling_records(ctx), ctx.policy)
    return _current(tool, found, ctx)


def authority_result(ctx: RuleContext) -> AuthorityResult:
    """Tool 4's output for the package in ``ctx``."""
    tool = ToolName.CHECK_AUTHORITY
    found = ctx.output(tool, AuthorityResult)
    if found is None:
        return check_authority(ctx.records, controlling_records(ctx), ctx.policy)
    return _current(tool, found, ctx)


def review_notes(ctx: RuleContext) -> NotesResult:
    """Tool 5's output for the package in ``ctx``."""
    tool = ToolName.TRACK_REVIEW_NOTES
    found = ctx.output(tool, NotesResult)
    if found is None:
        return track_review_notes(ctx.records, controlling_records(ctx), ctx.policy)
    return _current(tool, found, ctx)


def low_confidence(confidence: float, ctx: RuleContext) -> bool:
    """A value read below the policy's OCR threshold is not trusted for a decision."""
    return confidence < ctx.policy.confidence.min_ocr_confidence


_UNCONFIRMED: dict[Unknown, tuple[Role, str]] = {
    Unknown.NO_MATRIX: (Role.PROJECT_MANAGER, "The approval authority matrix in force then"),
    Unknown.SIGNER_UNREADABLE: (Role.DOCUMENT_CONTROLLER, "A legible copy that shows who signed"),
    Unknown.IDENTITY_UNCLEAR: (
        Role.DOCUMENT_CONTROLLER,
        "Confirmation of who signed, by full name as listed in the authority matrix",
    ),
    Unknown.DATE_UNKNOWN: (Role.DOCUMENT_CONTROLLER, "A copy that shows the signing date"),
    Unknown.VALUE_UNKNOWN: (Role.BUYER, "The total value of the controlling purchase order"),
    Unknown.ACTIONS_UNSTATED: (
        Role.PROJECT_MANAGER,
        "The matrix columns or delegation wording that say which actions are allowed",
    ),
    Unknown.WINDOW_UNSTATED: (Role.PROJECT_MANAGER, "The delegation's start and end dates"),
    Unknown.DELEGATOR_UNCLEAR: (
        Role.PROJECT_MANAGER,
        "The authority matrix row that gives the delegator this authority",
    ),
}


def first_unknown(check: AuthorityCheck) -> Unknown:
    """The first reason tool 4 could not settle ``check``, from the check or its paths."""
    unknowns = check.unknowns or [u for path in check.paths for u in path.unknowns]
    return unknowns[0] if unknowns else Unknown.SIGNER_UNREADABLE


def unconfirmed_authority(check: AuthorityCheck) -> HandoffHint:
    """Who can settle an authority check that tool 4 could not, and with what evidence."""
    act = check.act
    unknown = first_unknown(check)
    role, needed = _UNCONFIRMED[unknown]
    question = None
    if unknown is Unknown.IDENTITY_UNCLEAR and check.possible_names:
        names = " or ".join(repr(n) for n in check.possible_names)
        question = f"Is {act.signer!r}, who signed {act.doc_id}, the same person as {names}?"
    return HandoffHint(
        role=role,
        reason=f"{check.detail[0].upper()}{check.detail[1:]}.",
        evidence_needed=f"{needed} ({act.doc_id}).",
        question=question,
    )
