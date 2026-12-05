"""Microsoft Project XML files (MSPDI), read with ``defusedxml``.

MSPDI holds each task in a ``Task`` element of the ``http://schemas.microsoft.com/project``
namespace. Durations are ISO 8601 (``PT80H0M0S``), and slack and link lag are in tenths
of a minute; both convert to working days with the project's ``MinutesPerDay``. An
activity's code is the value of the extended attribute aliased ``Activity ID``, the way
P6 and most exporters write it, or ``UID <n>`` when there is none. XML has no line
numbers that survive parsing, so each citation names its task and field instead
(``Task[UID=3]/TotalSlack``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeTree
from defusedxml.common import DefusedXmlException

from releasegate_core.records import ActivityLink, Grounded, LinkType, ScheduleActivity
from releasegate_docai.extract.schedule.common import (
    Citer,
    field_date,
    is_delivery,
    package_tag,
    whole_days,
)

NAMESPACE = "http://schemas.microsoft.com/project"
_NS = {"p": NAMESPACE}

LINK_TYPES = {"0": LinkType.FF, "1": LinkType.FS, "2": LinkType.SF, "3": LinkType.SS}
FINISH_CONSTRAINTS = frozenset({"3", "7"})
"""Must finish on and finish no later than. On a delivery milestone, their date is the
required-on-site date."""

_DURATION = re.compile(r"^PT(?P<h>\d+(?:\.\d+)?)H(?P<m>\d+(?:\.\d+)?)M(?P<s>\d+(?:\.\d+)?)S$")


class MspError(ValueError):
    """The bytes are not a Microsoft Project XML file."""


def is_project_xml(data: bytes) -> bool:
    head = data[:2048].lstrip(b"\xef\xbb\xbf").lstrip()
    return head.startswith(b"<") and NAMESPACE.encode() in head


def _text(element: Element, tag: str) -> str:
    found = element.find(f"p:{tag}", _NS)
    return (found.text or "").strip() if found is not None else ""


def duration_minutes(text: str) -> Decimal | None:
    """Minutes in an MSPDI duration such as ``PT80H0M0S``."""
    match = _DURATION.match(text)
    if match is None:
        return None
    return Decimal(match["h"]) * 60 + Decimal(match["m"]) + Decimal(match["s"]) / 60


@dataclass(slots=True)
class _Task:
    element: Element
    uid: str
    citer: Citer

    def grounded(self, tag: str) -> Grounded[str] | None:
        text = _text(self.element, tag)
        if not text:
            return None
        evidence = self.citer.evidence(text, locator=f"Task[UID={self.uid}]/{tag}")
        return Grounded[str](value=text, evidence=evidence)

    def day(self, tag: str) -> Grounded[date] | None:
        text = self.grounded(tag)
        if text is None:
            return None
        day = field_date(text.value)
        if day is None:
            self.citer.issue(f"schedule.{tag}", "unreadable", f"task {self.uid}: {text.value!r}")
            return None
        return Grounded[date](value=day, evidence=text.evidence)


def _code(task: Element, activity_field: str | None, uid: str) -> str:
    if activity_field is not None:
        for attribute in task.findall("p:ExtendedAttribute", _NS):
            if _text(attribute, "FieldID") == activity_field and _text(attribute, "Value"):
                return _text(attribute, "Value")
    return f"UID {uid}"


def _activity_field(project: Element) -> str | None:
    for attribute in project.findall("p:ExtendedAttributes/p:ExtendedAttribute", _NS):
        if _text(attribute, "Alias").casefold() == "activity id":
            return _text(attribute, "FieldID") or None
    return None


def _minutes_per_day(project: Element, citer: Citer) -> Decimal | None:
    try:
        minutes = Decimal(_text(project, "MinutesPerDay") or "480")
    except InvalidOperation:
        minutes = Decimal(0)
    if minutes <= 0:
        citer.issue("schedule.MinutesPerDay", "unreadable", "no usable minutes per day")
        return None
    return minutes


def _calendar_names(project: Element) -> dict[str, str]:
    return {
        _text(c, "UID"): _text(c, "Name") for c in project.findall("p:Calendars/p:Calendar", _NS)
    }


def activities_from_project_xml(data: bytes, citer: Citer) -> list[ScheduleActivity]:
    """The activities of every task that is not a summary, each value cited by its task."""
    try:
        project = SafeTree.fromstring(data)
    except (SafeTree.ParseError, DefusedXmlException) as error:
        raise MspError(f"not readable as Microsoft Project XML: {error}") from error
    if project.tag != f"{{{NAMESPACE}}}Project":
        raise MspError("the root element is not a Microsoft Project <Project>")
    per_day = _minutes_per_day(project, citer)
    names = _calendar_names(project)
    project_calendar = names.get(_text(project, "CalendarUID"))
    activity_field = _activity_field(project)
    tasks: dict[str, tuple[_Task, str]] = {}
    for element in project.findall("p:Tasks/p:Task", _NS):
        uid = _text(element, "UID")
        if not uid or uid == "0" or _text(element, "Summary") == "1":
            continue
        task = _Task(element=element, uid=uid, citer=citer)
        tasks[uid] = (task, _code(element, activity_field, uid))
    activities: list[ScheduleActivity] = []
    for uid, (task, code) in tasks.items():
        name = task.grounded("Name")
        if name is None:
            citer.issue("schedule.Name", "missing", f"task {uid} has no name")
            continue
        duration: int | None = None
        duration_text = _text(task.element, "Duration")
        minutes = duration_minutes(duration_text) if duration_text else None
        if minutes is not None and per_day is not None:
            duration = whole_days(minutes, per_day)
            if duration is None:
                citer.issue("schedule.Duration", "inexact", f"task {uid}: {duration_text}")
        total_float: Grounded[int] | None = None
        slack = task.grounded("TotalSlack")
        if slack is not None and per_day is not None:
            days = whole_days(slack.value, per_day * 10)
            if days is None:
                citer.issue("schedule.TotalSlack", "inexact", f"task {uid}: {slack.value}")
            else:
                total_float = Grounded[int](value=days, evidence=slack.evidence, unit="days")
        ros = (
            task.day("ConstraintDate")
            if _text(task.element, "ConstraintType") in FINISH_CONSTRAINTS
            and is_delivery(name.value, code)
            else None
        )
        links: list[ActivityLink] = []
        for link in task.element.findall("p:PredecessorLink", _NS):
            predecessor = tasks.get(_text(link, "PredecessorUID"))
            kind = LINK_TYPES.get(_text(link, "Type") or "1")
            lag = whole_days(_text(link, "LinkLag") or "0", per_day * 10) if per_day else None
            if predecessor is None or kind is None or lag is None:
                detail = f"task {uid}: a link was not read"
                citer.issue("schedule.PredecessorLink", "unresolved", detail)
                continue
            links.append(ActivityLink(predecessor=predecessor[1], link_type=kind, lag_days=lag))
        critical = _text(task.element, "Critical")
        calendar_uid = _text(task.element, "CalendarUID")
        activities.append(
            ScheduleActivity(
                doc_id=citer.doc_id,
                activity_code=code,
                name=name,
                package_tag=package_tag(name),
                duration_days=duration,
                start_date=task.day("ActualStart") or task.day("Start"),
                finish_date=task.day("ActualFinish") or task.day("Finish"),
                ros_date=ros,
                total_float_days=total_float,
                critical=critical == "1" if critical in {"0", "1"} else None,
                calendar=names.get(calendar_uid, project_calendar),
                predecessors=links,
            )
        )
    return activities


__all__ = [
    "NAMESPACE",
    "MspError",
    "activities_from_project_xml",
    "duration_minutes",
    "is_project_xml",
]
