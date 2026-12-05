"""Release calendar: dates from specialist outputs, as JSON events and as an ICS feed (RG-203).

The engine is deterministic Python with no model call and no network access. It reads
envelopes the specialists already returned and writes two kinds of all-day event:

* **Hand-off due.** Every hand-off with a ``due_date`` becomes one event for the role
  that must act. Identical hand-offs from several envelopes (for example a readiness
  verdict and a release window waiting on the same supplier answer) become one event
  that lists every source.
* **Release dates.** A ``compute_release_window`` envelope with status ``ok`` gives
  its ``latest_release`` and ``optimistic_release`` dates. Slack is counted in code
  from the calendar's ``as_of``. A window that has already closed stays in the
  calendar and says how many days ago it closed. A window with no date is listed in
  ``skipped`` and never guessed.

Each event cites the evidence its date rests on. :func:`to_ics` writes the events as an
RFC 5545 calendar that any calendar application can import or subscribe to.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Final

from releasegate_actions.engine import RULE_FAMILIES
from releasegate_actions.templates import role_name, sentence
from releasegate_core.calendar import (
    CalendarEvent,
    CalendarEventKind,
    CalendarRequest,
    CalendarResult,
    CalendarSource,
)
from releasegate_core.enums import EnvelopeStatus, EvidenceKind, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff

PRODID: Final = "-//ReleaseGate//Release calendar//EN"
SYNTHETIC_MARK: Final = "SYNTHETIC DATA."
RELEASE_KINDS: Final = (CalendarEventKind.LATEST_RELEASE, CalendarEventKind.OPTIMISTIC_RELEASE)
KIND_ORDER: Final = (CalendarEventKind.HANDOFF_DUE, *RELEASE_KINDS)
RELEASE_LABELS: Final[dict[CalendarEventKind, str]] = {
    CalendarEventKind.LATEST_RELEASE: "latest safe release",
    CalendarEventKind.OPTIMISTIC_RELEASE: "optimistic release",
}
SHA_PREFIX: Final = 12
"""Characters of a document's sha256 printed in a description."""
MAX_LINE_OCTETS: Final = 75
"""RFC 5545 §3.1: content lines are folded so no line exceeds 75 octets."""


@dataclass
class _Event:
    kind: CalendarEventKind
    project: str | None
    package: str | None
    role: Role | None
    rule: str | None
    reason: str
    dates: list[dt.date] = field(default_factory=list[dt.date])
    handoff: Handoff | None = None
    sources: list[CalendarSource] = field(default_factory=list[CalendarSource])
    citations: list[Evidence] = field(default_factory=list[Evidence])

    def merge(
        self, date: dt.date, sources: Iterable[CalendarSource], citations: Iterable[Evidence]
    ) -> None:
        if date not in self.dates:
            self.dates.append(date)
        self.sources += [s for s in sources if s not in self.sources]
        self.citations += [c for c in citations if c not in self.citations]

    @property
    def uid(self) -> str:
        parts = (
            self.project or "",
            self.package or "",
            self.kind.value,
            self.role.value if self.role else "",
            self.rule or "",
            self.reason,
        )
        digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()
        return f"{digest[:32]}@releasegate"


def calendar_events(request: CalendarRequest) -> CalendarResult:
    """Collect the due dates and release dates of the given envelopes, in date order."""
    envelopes = request.envelopes
    as_of = max(e.as_of for e in envelopes)
    today = as_of.date()
    synthetic = any(e.synthetic_data for e in envelopes)
    planned: dict[str, _Event] = {}
    skipped: list[str] = []

    for envelope in envelopes:
        for handoff in _handoffs(envelope):
            if handoff.due_date is not None:
                _plan_handoff(planned, envelope, handoff)
        if envelope.tool is ToolName.COMPUTE_RELEASE_WINDOW:
            _plan_window(planned, envelope, skipped)

    events = [_render(e, today=today, synthetic=synthetic) for e in planned.values()]
    events.sort(
        key=lambda e: (e.date, KIND_ORDER.index(e.kind), e.project_id or "", e.package_id or "")
    )
    return CalendarResult(
        name=_name(envelopes, synthetic=synthetic),
        as_of=as_of,
        events=events,
        skipped=skipped,
        synthetic_data=synthetic,
    )


def _handoffs(envelope: Envelope) -> list[Handoff]:
    handoffs = list(envelope.handoffs)
    if envelope.handoff is not None and envelope.handoff not in handoffs:
        handoffs.insert(0, envelope.handoff)
    return handoffs


def _plan_handoff(planned: dict[str, _Event], envelope: Envelope, handoff: Handoff) -> None:
    assert handoff.due_date is not None
    event = _Event(
        kind=CalendarEventKind.HANDOFF_DUE,
        project=envelope.project_id,
        package=envelope.package_id,
        role=handoff.role,
        rule=handoff.rule,
        reason=handoff.reason,
        handoff=handoff,
    )
    source = CalendarSource(run_id=envelope.run_id, tool=envelope.tool, rule=handoff.rule)
    planned.setdefault(event.uid, event).merge(
        handoff.due_date, [source], _handoff_evidence(envelope, handoff)
    )


def _handoff_evidence(envelope: Envelope, handoff: Handoff) -> list[Evidence]:
    """Evidence behind a hand-off, from the envelope that raised it.

    The open findings of the hand-off's rule come first. When its rule has only passing
    findings (a partial release, say), those are cited. Otherwise every open finding of
    the envelope is cited, which may be none.
    """
    open_findings = [f for f in envelope.findings if f.status is not RuleStatus.PASS]
    if handoff.rule is not None:
        names = (handoff.rule, *RULE_FAMILIES.get(handoff.rule, ()))
        in_rule = [f for f in envelope.findings if _in_family(f, names)]
        chosen = [f for f in in_rule if f in open_findings] or in_rule
        if chosen:
            return _evidence(chosen)
    return _evidence(open_findings)


def _in_family(finding: Finding, names: Iterable[str]) -> bool:
    return any(finding.rule == n or finding.rule.startswith(f"{n}.") for n in names)


def _evidence(findings: Iterable[Finding]) -> list[Evidence]:
    cited: list[Evidence] = []
    for finding in findings:
        cited += [e for e in finding.evidence if e not in cited]
    return cited


def _plan_window(planned: dict[str, _Event], envelope: Envelope, skipped: list[str]) -> None:
    where = _where(envelope.project_id, envelope.package_id)
    if envelope.status is not EnvelopeStatus.OK:
        skipped.append(
            f"{where}: the release window is {envelope.status.value}, so it gives no date"
        )
        return
    source = CalendarSource(run_id=envelope.run_id, tool=envelope.tool)
    citations = _evidence(envelope.findings)
    for kind in RELEASE_KINDS:
        date = _iso_date(envelope.result.get(kind.value))
        if date is None:
            skipped.append(f"{where}: the release window gives no {RELEASE_LABELS[kind]} date")
            continue
        event = _Event(
            kind=kind,
            project=envelope.project_id,
            package=envelope.package_id,
            role=None,
            rule=None,
            reason=kind.value,
        )
        planned.setdefault(event.uid, event).merge(date, [source], citations)


def _iso_date(value: object) -> dt.date | None:
    """A ``YYYY-MM-DD`` date from an untyped window result; anything else gives ``None``."""
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _render(event: _Event, *, today: dt.date, synthetic: bool) -> CalendarEvent:
    date = min(event.dates)
    where = _where(event.project, event.package)
    if event.kind is CalendarEventKind.HANDOFF_DUE:
        assert event.role is not None
        assert event.handoff is not None
        rule = f" ({event.rule})" if event.rule else ""
        title = f"{event.package or where}: {role_name(event.role)} to act{rule}"
        lines = _handoff_lines(event, event.handoff, date)
    else:
        title = f"{event.package or where}: {RELEASE_LABELS[event.kind]}"
        lines = [
            f"{RELEASE_LABELS[event.kind].capitalize()} date for {where}: {date.isoformat()}.",
            _slack(date, today),
        ]
    description = "\n".join(
        [
            *([SYNTHETIC_MARK] if synthetic else []),
            *lines,
            "",
            "Sources:",
            *(_source_line(s) for s in event.sources),
            "",
            "Evidence:" if event.citations else "Evidence: none attached in the source run.",
            *(f"[{n}] {_citation_line(c)}" for n, c in enumerate(event.citations, 1)),
        ]
    )
    return CalendarEvent(
        uid=event.uid,
        kind=event.kind,
        date=date,
        project_id=event.project,
        package_id=event.package,
        title=title,
        description=description,
        role=event.role,
        sources=event.sources,
        citations=event.citations,
        synthetic_data=synthetic,
    )


def _handoff_lines(event: _Event, handoff: Handoff, date: dt.date) -> list[str]:
    assert event.role is not None
    where = _where(event.project, event.package)
    lines = [
        f"Due {date.isoformat()} for the {role_name(event.role)} on {where}.",
        f"Reason: {sentence(handoff.reason)}",
        f"Evidence needed: {sentence(handoff.evidence_needed)}",
    ]
    if handoff.question:
        lines.append(f"Question: {handoff.question}")
    later = sorted(d for d in event.dates if d != date)
    if later:
        lines.append(
            "Later due dates given for the same hand-off: " + ", ".join(map(str, later)) + "."
        )
    return lines


def _slack(date: dt.date, today: dt.date) -> str:
    days = (date - today).days
    as_of = today.isoformat()
    if days > 0:
        return f"Open: {days} day{'s' if days != 1 else ''} left as of {as_of}."
    if days == 0:
        return f"Closes today, {as_of}."
    return f"Closed: this date passed {-days} day{'s' if days != -1 else ''} before {as_of}."


def _source_line(source: CalendarSource) -> str:
    rule = f", rule {source.rule}" if source.rule else ""
    return f"- run {source.run_id}, tool {source.tool.value}{rule}"


def _citation_line(evidence: Evidence) -> str:
    quote = f'"{evidence.quote}"'
    if evidence.kind is EvidenceKind.DOCUMENT:
        sha = (evidence.sha256 or "")[:SHA_PREFIX]
        return f"{evidence.doc_id}, {_location(evidence)}: {quote} (sha256 {sha})"
    label = " ".join(p for p in (evidence.kind.value, evidence.source) if p)
    return f"{label}: {quote}"


def _location(evidence: Evidence) -> str:
    if evidence.page is not None:
        return f"page {evidence.page}"
    if evidence.row is not None:
        sheet = f"{evidence.sheet} " if evidence.sheet else ""
        return f"{sheet}row {evidence.row}"
    return evidence.locator or "document"


def _where(project: str | None, package: str | None) -> str:
    return "/".join(p for p in (project, package) if p) or "unscoped envelope"


def _name(envelopes: Iterable[Envelope], *, synthetic: bool) -> str:
    projects = sorted({e.project_id for e in envelopes if e.project_id})
    scope = ", ".join(projects) if projects else "all projects"
    return f"ReleaseGate release dates: {scope}" + (" (SYNTHETIC)" if synthetic else "")


def to_ics(result: CalendarResult) -> str:
    """Write a calendar as RFC 5545 text: CRLF line ends, folded lines, escaped values."""
    stamp = result.as_of.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(result.name)}",
    ]
    for event in result.events:
        categories = "HAND-OFF" if event.kind is CalendarEventKind.HANDOFF_DUE else "RELEASE"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event.uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{event.date.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(event.date + dt.timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:{escape_text(event.title)}",
            f"DESCRIPTION:{escape_text(event.description)}",
            f"CATEGORIES:{categories}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(fold_line(line) + "\r\n" for line in lines)


def escape_text(value: str) -> str:
    """Escape an RFC 5545 TEXT value: backslash, semicolon, comma and line breaks."""
    value = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return value.replace("\r\n", "\\n").replace("\r", "\\n").replace("\n", "\\n")


def fold_line(line: str) -> str:
    """Fold one content line at 75 octets, never inside a UTF-8 character (RFC 5545 §3.1)."""
    parts: list[str] = []
    current = ""
    size = 0
    limit = MAX_LINE_OCTETS
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > limit:
            parts.append(current)
            current, size = "", 0
            limit = MAX_LINE_OCTETS - 1
        current += char
        size += width
    parts.append(current)
    return "\r\n ".join(parts)


__all__ = ["calendar_events", "escape_text", "fold_line", "to_ics"]
