"""Schedule importers (RG-042): Primavera P6 XER and Microsoft Project XML.

:func:`read_schedule` reads either format into ``ScheduleActivity`` records. Both are
structured files, so no model is involved: every value is the text of one named field,
cited by its location, and converted to working days only when the conversion is exact.
The readers are our own, written with the standard library and ``defusedxml``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from releasegate_core.records import ExtractionIssue, ScheduleActivity
from releasegate_docai.extract.schedule.common import Citer
from releasegate_docai.extract.schedule.msp import (
    MspError,
    activities_from_project_xml,
    is_project_xml,
)
from releasegate_docai.extract.schedule.xer import (
    XER_HEADER,
    XerError,
    activities_from_xer,
    parse_xer,
)


@dataclass(slots=True)
class ScheduleExtraction:
    """The activities read from one schedule file and the issues met reading it."""

    activities: list[ScheduleActivity] = field(default_factory=list[ScheduleActivity])
    issues: list[ExtractionIssue] = field(default_factory=list[ExtractionIssue])


def read_schedule(
    data: bytes, *, doc_id: str, sha256: str, file_name: str | None = None
) -> ScheduleExtraction:
    """Read a P6 XER export or a Microsoft Project XML file.

    Anything else, or a file that does not parse, gives no activities and an issue
    saying why.
    """
    citer = Citer(doc_id=doc_id, sha256=sha256)
    try:
        if data.lstrip(b"\xef\xbb\xbf").startswith(XER_HEADER):
            activities = activities_from_xer(parse_xer(data), citer)
        elif is_project_xml(data):
            activities = activities_from_project_xml(data, citer)
        else:
            citer.issue(
                "document",
                "unsupported_format",
                f"{file_name or 'the file'} is neither a P6 XER nor a Microsoft Project XML export",
            )
            return ScheduleExtraction(issues=citer.issues)
    except (XerError, MspError) as error:
        citer.issue("document", "unreadable", f"{file_name or 'the file'}: {error}")
        return ScheduleExtraction(issues=citer.issues)
    if not activities:
        citer.issue("document", "empty", f"{file_name or 'the file'} lists no activities")
    return ScheduleExtraction(activities=activities, issues=citer.issues)


__all__ = ["ScheduleExtraction", "read_schedule"]
