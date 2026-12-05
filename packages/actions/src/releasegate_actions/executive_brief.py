"""Build a weekly brief from judgments and dates that already have source runs."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from releasegate_actions.calendar import calendar_events
from releasegate_actions.templates import role_name
from releasegate_core.calendar import CalendarEventKind, CalendarRequest
from releasegate_core.enums import DecisionStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.executive_brief import (
    BriefPackage,
    BriefWindow,
    ExecutiveBrief,
    ExecutiveBriefRequest,
)

type PackageKey = tuple[str, str]
type ResultKey = tuple[PackageKey, ToolName]

_VERDICT = ToolName.CHECK_RELEASE_READINESS
_WINDOW = ToolName.COMPUTE_RELEASE_WINDOW


class BriefInputError(ValueError):
    """The inputs cannot establish one unambiguous summary per package."""


def _latest_results(envelopes: list[Envelope]) -> dict[ResultKey, Envelope]:
    latest: dict[ResultKey, Envelope] = {}
    seen_times: dict[tuple[ResultKey, datetime], str] = {}
    seen_runs: dict[str, Envelope] = {}
    for envelope in envelopes:
        project, package = envelope.project_id, envelope.package_id
        if envelope.tool not in (_VERDICT, _WINDOW) or not project or not package:
            raise BriefInputError("Supply package-scoped readiness verdicts and release windows.")
        if envelope.tool == _VERDICT and envelope.status.value not in DecisionStatus:
            raise BriefInputError("Each readiness verdict must have a release decision status.")

        existing = seen_runs.setdefault(envelope.run_id, envelope)
        if existing != envelope:
            raise BriefInputError("A run ID must identify just one envelope.")
        key = ((project, package), envelope.tool)
        run_at_time = seen_times.setdefault((key, envelope.as_of), envelope.run_id)
        if run_at_time != envelope.run_id:
            raise BriefInputError("Two runs for one package and tool share the same as_of time.")
        if key not in latest or envelope.as_of > latest[key].as_of:
            latest[key] = envelope
    return latest


def _windows(
    windows: dict[PackageKey, Envelope], start: date, end: date
) -> dict[PackageKey, BriefWindow]:
    if not windows:
        return {}
    calendar = calendar_events(CalendarRequest(envelopes=list(windows.values())))
    latest = {
        event.sources[0].run_id: event
        for event in calendar.events
        if event.kind == CalendarEventKind.LATEST_RELEASE and event.citations
    }
    result: dict[PackageKey, BriefWindow] = {}
    for key, source in windows.items():
        event = latest.get(source.run_id)
        if event is not None:
            result[key] = BriefWindow(
                run_id=source.run_id,
                as_of=source.as_of,
                latest_release=event.date,
                days_left=(event.date - start).days,
                due_this_week=start <= event.date <= end,
                citations=event.citations,
            )
    return result


def executive_brief(request: ExecutiveBriefRequest) -> ExecutiveBrief:
    results = _latest_results(request.envelopes)
    verdicts = {key: envelope for (key, tool), envelope in results.items() if tool == _VERDICT}
    windows = {key: envelope for (key, tool), envelope in results.items() if tool == _WINDOW}
    if not verdicts or windows.keys() - verdicts.keys():
        raise BriefInputError("Each package in the brief must have a readiness verdict.")
    if any(
        source.synthetic_data != verdicts[key].synthetic_data for key, source in windows.items()
    ):
        raise BriefInputError("The verdict and release window must agree on synthetic data.")

    try:
        start = max(envelope.as_of for envelope in results.values()).astimezone(UTC).date()
        end = start + timedelta(days=6)
    except OverflowError as exc:
        raise BriefInputError(
            "The selected runs are outside the supported briefing dates."
        ) from exc
    dates = _windows(windows, start, end)
    rows = [
        BriefPackage(
            project_id=project,
            package_id=package,
            run_id=verdict.run_id,
            as_of=verdict.as_of,
            status=DecisionStatus(verdict.status.value),
            synthetic_data=verdict.synthetic_data,
            summary=verdict.summary,
            findings=verdict.findings,
            handoffs=verdict.handoffs or ([verdict.handoff] if verdict.handoff is not None else []),
            window=dates.get((project, package)),
        )
        for (project, package), verdict in sorted(verdicts.items())
    ]
    return ExecutiveBrief(
        week_starts=start,
        week_ends=end,
        synthetic_data=any(row.synthetic_data for row in rows),
        packages=rows,
    )


def _week_label(due: date, brief: ExecutiveBrief) -> str:
    if due < brief.week_starts:
        return " (overdue)"
    return " (this week)" if due <= brief.week_ends else ""


def brief_text(brief: ExecutiveBrief) -> str:
    lines = [f"Weekly release briefing | {brief.week_starts} to {brief.week_ends} (UTC)"]
    if brief.synthetic_data:
        lines.append("Contains SYNTHETIC DATA.")
    for row in brief.packages:
        marker = " (synthetic)" if row.synthetic_data else ""
        status = row.status.value.replace("_", " ").capitalize()
        as_of = row.as_of.date()
        heading = f"{row.project_id}/{row.package_id}{marker} | {status} on {as_of} [{row.run_id}]"
        lines.extend(["", heading, row.summary])
        if row.status is DecisionStatus.READY_PARTIAL:
            lines.extend(
                f"- Partial release scope | {finding.detail}"
                for finding in row.findings
                if finding.rule == "R9"
            )
        for handoff in row.handoffs:
            due = handoff.due_date
            deadline = f" | due {due}{_week_label(due, brief)}" if due is not None else ""
            lines.append(f"- {role_name(handoff.role)} | {handoff.evidence_needed}{deadline}")
        window = row.window
        if window is not None:
            label = _week_label(window.latest_release, brief)
            timing = (
                f"{window.days_left} days left"
                if window.days_left >= 0
                else f"{-window.days_left} days past the release deadline"
            )
            lines.append(
                f"- Latest safe release on {window.latest_release}{label} | {timing}. "
                f"Window from {window.as_of.date()} [{window.run_id}]."
            )
        else:
            lines.append("- Latest safe release is unknown.")
    return "\n".join(lines) + "\n"
