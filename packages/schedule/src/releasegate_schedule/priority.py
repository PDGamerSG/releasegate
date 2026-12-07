"""``rank_release_priority`` (SPEC §5 tool 8, §7.2): what to chase first, across projects.

Each package is ranked from its ``check_release_readiness`` verdict and its
``compute_release_window`` envelope, by these keys in order:

1. **Urgency group.** ``ready`` and ``ready_partial`` with negative slack come first
   because they can be released today. Then rank by severity: ``blocked`` with negative
   slack, ``blocked``, ``needs_human``, ``ready_partial``, ``ready``. A package with
   no verdict ranks with ``needs_human``.
2. **Slack**, ascending. Unknown slack (no window, or a window that needs a person) comes
   first, because a window nobody can compute may already have closed.
3. **Total float** of the linked schedule activity, ascending, critical activities first.
   Unknown float comes last within its group: it breaks no tie.
4. **Cost of delay per day**, descending, when the policy gives one.
5. Project id, then package id, so the order is stable and deterministic.

Each row says what to do next, who does it and by when. The action comes from the
verdict's primary hand-off (a supplier hand-off is owned by the buyer, who asks the
supplier); a ready package's action is to release it. The due date is the earlier of the
hand-off's due date and the window's action due date, and never earlier than ``as_of``:
an overdue action is due today and says how many days late it is. Every row cites the
evidence behind its keys and names the runs it came from. No model is called.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final

from pydantic import ValidationError

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.priority import PriorityResult, PriorityRow, PrioritySource
from releasegate_core.release_window import ReleaseWindowResult
from releasegate_schedule.window import QUOTE_VALIDITY_RULE

SORT_KEYS: Final = [
    "urgency: overdue ready and ready_partial releases first, then by severity "
    "(blocked with negative slack, blocked, needs_human, ready_partial, ready)",
    "slack_days ascending, unknown first",
    "total float ascending, critical first, unknown last",
    "cost of delay per day descending, unknown last",
    "project_id, then package_id",
]
SEVERITY_LABELS: Final = (
    "blocked with the window closed",
    "blocked",
    "needs a person",
    "ready for a partial release",
    "ready",
)
WINDOW_INPUTS: Final = ("ros_date", "lead_time", "total_float", "cost_of_delay_per_day_usd")
"""Window inputs whose evidence each row cites: the facts its sort keys rest on."""
RELEASE_STATUSES: Final = (EnvelopeStatus.READY, EnvelopeStatus.READY_PARTIAL)
ASSESSMENT_RULE: Final = "assessment_inputs"


class PriorityInputError(ValueError):
    """The envelopes cannot be ranked, for example two verdicts for one package."""


@dataclass(frozen=True)
class _Package:
    project: str
    package: str
    readiness: Envelope | None
    window: Envelope | None


def rank_release_priority(envelopes: Sequence[Envelope], *, run_id: str | None = None) -> Envelope:
    """Tool 8's ``releasegate/1.0`` envelope: every package in ``envelopes``, ranked."""
    started = time.perf_counter()
    if not envelopes:
        raise PriorityInputError("Supply at least one readiness verdict or release window.")
    packages = _group(envelopes)
    as_of = max(e.as_of for e in envelopes)
    today = _today(packages, as_of.date())
    holds = [_release_hold(p, today) for p in packages]
    keyed = [
        (_key(p, hold), _row_fields(p, today, hold))
        for p, hold in zip(packages, holds, strict=True)
    ]
    keyed.sort(key=lambda pair: pair[0])
    rows = [
        PriorityRow.model_validate({"rank": n, **fields}) for n, (_, fields) in enumerate(keyed, 1)
    ]
    projects = sorted({p.project for p in packages})
    result = PriorityResult(as_of_date=today, projects=projects, sort_keys=SORT_KEYS, rows=rows)
    handoffs = [hold for hold in holds if hold is not None]
    envelope = Envelope(
        tool=ToolName.RANK_RELEASE_PRIORITY,
        run_id=run_id or new_id(IdPrefix.RUN),
        as_of=as_of,
        project_id=projects[0] if len(projects) == 1 else None,
        synthetic_data=any(e.synthetic_data for e in envelopes),
        status=EnvelopeStatus.NEEDS_HUMAN if handoffs else EnvelopeStatus.OK,
        confidence=round(min(e.confidence for e in envelopes), 2),
        confidence_basis=["deterministic_sort", "min_input_confidence"],
        summary=_summary(rows, projects),
        findings=[
            finding
            for p, hold in zip(packages, holds, strict=True)
            if hold is not None
            for finding in _hold_findings(p, hold)
        ],
        handoff=handoffs[0] if handoffs else None,
        handoffs=handoffs,
        result=result.model_dump(mode="json"),
        warnings=_warnings(packages),
    )
    elapsed = int((time.perf_counter() - started) * 1000)
    return envelope.model_copy(update={"timing_ms": elapsed})


# --- grouping ----------------------------------------------------------------------------


def _group(envelopes: Sequence[Envelope]) -> list[_Package]:
    found: dict[tuple[str, str], dict[ToolName, Envelope]] = {}
    for envelope in envelopes:
        if envelope.tool not in (ToolName.CHECK_RELEASE_READINESS, ToolName.COMPUTE_RELEASE_WINDOW):
            raise PriorityInputError(
                "Only check_release_readiness and compute_release_window envelopes can be "
                f"ranked, not {envelope.tool.value} (run {envelope.run_id})."
            )
        if not envelope.project_id or not envelope.package_id:
            raise PriorityInputError(
                f"Run {envelope.run_id} names no project and package, so it cannot be ranked."
            )
        tools = found.setdefault((envelope.project_id, envelope.package_id), {})
        if envelope.tool in tools:
            raise PriorityInputError(
                f"Two {envelope.tool.value} results for {envelope.project_id}/"
                f"{envelope.package_id}: runs {tools[envelope.tool].run_id} and "
                f"{envelope.run_id}. Supply the latest one only."
            )
        tools[envelope.tool] = envelope
    return [
        _Package(
            project=project,
            package=package,
            readiness=tools.get(ToolName.CHECK_RELEASE_READINESS),
            window=tools.get(ToolName.COMPUTE_RELEASE_WINDOW),
        )
        for (project, package), tools in sorted(found.items())
    ]


def _window(package: _Package) -> ReleaseWindowResult | None:
    """The window's result, when it is a complete window this code can read."""
    if package.window is None or package.window.status is EnvelopeStatus.ERROR:
        return None
    try:
        return ReleaseWindowResult.model_validate(package.window.result)
    except ValidationError:
        return None


def _today(packages: Iterable[_Package], fallback: date) -> date:
    dates = [w.as_of_date for p in packages if (w := _window(p)) is not None]
    return max(dates, default=fallback)


def _release_hold(package: _Package, today: date) -> Handoff | None:
    readiness = package.readiness
    if readiness is None or readiness.status not in RELEASE_STATUSES:
        return None
    window = _window(package)
    input_hash = readiness.result.get("input_hash")
    if (
        isinstance(input_hash, str)
        and input_hash
        and window is not None
        and package.window is not None
        and readiness.as_of == package.window.as_of
        and any(i.name == "assessment_input_hash" and i.value == input_hash for i in window.inputs)
    ):
        if package.window.status is EnvelopeStatus.OK:
            return None
        return package.window.handoff
    scope = f"{package.project}/{package.package}"
    reason = f"Readiness and release window for {scope} must use the same assessment inputs."
    return Handoff(
        role=Role.BUYER,
        reason=reason,
        evidence_needed=f"Readiness and window from a new assess_package run for {scope}, "
        "using the current source files and assessment date.",
        question=f"Rerun assess_package for {scope} with the current source files.",
        rule=ASSESSMENT_RULE,
        due_date=today,
    )


def _hold_findings(package: _Package, hold: Handoff) -> list[Finding]:
    if hold.rule == ASSESSMENT_RULE:
        return [Finding(rule=ASSESSMENT_RULE, status=RuleStatus.UNRESOLVED, detail=hold.reason)]
    window = package.window
    return (
        [f for f in window.findings if f.status is RuleStatus.UNRESOLVED]
        if window is not None
        else []
    )


def _firm_window(package: _Package) -> bool:
    return package.window is not None and package.window.status is EnvelopeStatus.OK


# --- sort keys ---------------------------------------------------------------------------


def _status(package: _Package, hold: Handoff | None) -> str:
    if hold is not None:
        return EnvelopeStatus.NEEDS_HUMAN.value
    if package.readiness is None:
        return "unknown"
    return package.readiness.status.value


def _severity(status: str, slack: int | None) -> int:
    match status:
        case "blocked":
            return 0 if slack is not None and slack < 0 else 1
        case "ready_partial":
            return 3
        case "ready":
            return 4
        case _:
            return 2


def _key(package: _Package, hold: Handoff | None) -> tuple[object, ...]:
    window = _window(package)
    slack = window.slack_days if window is not None and _firm_window(package) else None
    link = window.schedule_activity if window is not None else None
    total = link.total_float_days if link is not None else None
    critical = link.critical if link is not None and link.critical is not None else None
    if critical is None and total is not None:
        critical = total <= 0
    cost = window.cost_of_delay_per_day_usd if window is not None else None
    status = _status(package, hold)
    can_release = status in ("ready", "ready_partial")
    return (
        -1 if can_release and slack is not None and slack < 0 else _severity(status, slack),
        (0, 0) if slack is None else (1, slack),
        (0 if critical else 1, (0, total) if total is not None else (1, 0)),
        (0, -cost) if cost is not None else (1, Decimal(0)),
        package.project,
        package.package,
    )


# --- rows --------------------------------------------------------------------------------


def _row_fields(package: _Package, today: date, hold: Handoff | None) -> dict[str, object]:
    window = _window(package)
    firm = window if _firm_window(package) else None
    slack = firm.slack_days if firm is not None else None
    link = window.schedule_activity if window is not None else None
    critical = link.critical if link is not None else None
    total = link.total_float_days if link is not None else None
    if critical is None and total is not None:
        critical = total <= 0
    status = _status(package, hold)
    severity = _severity(status, slack)
    handoff = hold or _primary_handoff(package)
    action, owner = _action(package, window, handoff, hold)
    due, overdue = _due(handoff, firm, today)
    return {
        "project_id": package.project,
        "package_id": package.package,
        "status": status,
        "severity": severity,
        "slack_days": slack,
        "optimistic_slack_days": firm.optimistic_slack_days if firm is not None else None,
        "window_closed": firm.window_closed if firm is not None else None,
        "latest_release": firm.latest_release if firm is not None else None,
        "total_float_days": total,
        "critical": critical,
        "cost_of_delay_per_day_usd": window.cost_of_delay_per_day_usd if window else None,
        "next_action": action,
        "owner_role": owner,
        "due_date": due,
        "overdue_days": overdue,
        "reason": _reason(severity, window, slack, total, critical),
        "evidence": _evidence(package, window),
        "sources": [
            PrioritySource(run_id=e.run_id, tool=e.tool)
            for e in (package.readiness, package.window)
            if e is not None
        ],
    }


def _primary_handoff(package: _Package) -> Handoff | None:
    readiness = package.readiness
    if readiness is not None and readiness.status not in (
        EnvelopeStatus.READY,
        EnvelopeStatus.READY_PARTIAL,
    ):
        first = readiness.handoff or next(iter(readiness.handoffs), None)
        if first is not None:
            return first
    window = package.window
    if window is not None:
        return window.handoff or next(iter(window.handoffs), None)
    return None


def _action(
    package: _Package,
    window: ReleaseWindowResult | None,
    handoff: Handoff | None,
    hold: Handoff | None,
) -> tuple[str, Role]:
    if hold is not None and hold.rule == ASSESSMENT_RULE:
        return f"Rerun assess_package for {package.project}/{package.package}", hold.role
    if hold is not None and hold.rule == QUOTE_VALIDITY_RULE:
        return "Reconfirm the quoted lead time with the supplier", hold.role
    readiness = package.readiness
    if readiness is None:
        return "Run the release readiness check", Role.PROJECT_ENGINEER
    if hold is None and readiness.status in RELEASE_STATUSES:
        scope = "the authorized scope" if readiness.status is EnvelopeStatus.READY_PARTIAL else ""
        text = f"Release {scope} to manufacture".replace("  ", " ")
        if window is not None and window.window_closed and window.days_closed is not None:
            text += (
                f" now: the conservative window closed {window.days_closed} days ago; confirm "
                "the supplier can still meet the required-on-site date"
            )
        return text, Role.BUYER
    if handoff is None:
        return "Resolve the open readiness findings", Role.PROJECT_ENGINEER
    needed = _article(handoff.evidence_needed.rstrip("."))
    if handoff.role is Role.SUPPLIER:
        return f"Ask the supplier for {needed}", Role.BUYER
    return f"Get {needed} from the {handoff.role.value.replace('_', ' ')}", handoff.role


def _article(text: str) -> str:
    """Lower-case a leading article or plain word so the text reads inside a sentence."""
    first = text.split(" ", 1)[0]
    if first in {"A", "An", "The", "Written", "Which", "What"}:
        return text[0].lower() + text[1:]
    return text


def _due(
    handoff: Handoff | None, window: ReleaseWindowResult | None, today: date
) -> tuple[date | None, int | None]:
    candidates = [
        d
        for d in (
            handoff.due_date if handoff is not None else None,
            window.action_due_date if window is not None else None,
        )
        if d is not None
    ]
    if not candidates:
        return None, None
    due = min(candidates)
    if due < today:
        return today, (today - due).days
    return due, None


def _reason(
    severity: int,
    window: ReleaseWindowResult | None,
    slack: int | None,
    total: int | None,
    critical: bool | None,
) -> str:
    parts = [SEVERITY_LABELS[severity]]
    if slack is None:
        parts.append("slack unknown")
    elif slack < 0:
        parts.append(f"window closed {-slack} days ago")
    else:
        parts.append(f"{slack} days of slack")
    if total is not None:
        parts.append(f"{total} days of float" + (", critical path" if critical else ""))
    cost = window.cost_of_delay_per_day_usd if window is not None else None
    if cost is not None:
        parts.append(f"delay costs USD {cost:,.0f} a day")
    return "; ".join(parts) + "."


def _evidence(package: _Package, window: ReleaseWindowResult | None) -> list[Evidence]:
    cited: list[Evidence] = []
    for envelope in (package.readiness, package.window):
        if envelope is None:
            continue
        for finding in envelope.findings:
            if finding.status is not RuleStatus.PASS:
                cited += [e for e in finding.evidence if e not in cited]
    if window is not None:
        for item in window.inputs:
            if item.name in WINDOW_INPUTS:
                cited += [e for e in item.evidence if e not in cited]
    return cited


def _summary(rows: list[PriorityRow], projects: list[str]) -> str:
    scope = ", ".join(projects)
    first = rows[0]
    due = f", due {first.due_date.isoformat()}" if first.due_date else ""
    return (
        f"{len(rows)} package{'s' if len(rows) != 1 else ''} ranked across {scope}. First: "
        f"{first.project_id}/{first.package_id} ({first.status}): {first.next_action}, "
        f"owner {first.owner_role.value}{due}."
    )


def _warnings(packages: Iterable[_Package]) -> list[str]:
    warnings: list[str] = []
    for p in packages:
        if p.readiness is None:
            warnings.append(
                f"{p.project}/{p.package}: no readiness verdict, ranked as needing a person."
            )
        if p.window is None:
            warnings.append(f"{p.project}/{p.package}: no release window, slack unknown.")
    return warnings


__all__ = ["SORT_KEYS", "PriorityInputError", "rank_release_priority"]
