"""The release calendar (``/v1/calendar``, RG-203).

The routes read envelopes the specialists already returned and list their dates: each
hand-off that is due, and each release window's latest and optimistic release dates.
``/v1/calendar`` returns the events as JSON; ``/v1/calendar/ics`` returns the same
events as an RFC 5545 calendar to import or subscribe to. Nothing is stored, no model
is called and no connection is opened.
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from releasegate_actions.calendar import calendar_events, to_ics
from releasegate_core.calendar import CalendarRequest, CalendarResult

router = APIRouter(prefix="/calendar", tags=["calendar"])

ICS_MEDIA_TYPE = "text/calendar; charset=utf-8"


@router.post(
    "",
    summary="List the due dates and release dates in a set of results",
    description="Takes up to 200 `releasegate/1.0` envelopes from any packages of a "
    "project. Returns one all-day event per hand-off due date (identical hand-offs merged) "
    "and per release window's `latest_release` and `optimistic_release`, each citing the "
    "evidence its date rests on. Windows without a date are listed in `skipped`.",
)
def calendar(request: CalendarRequest) -> CalendarResult:
    return calendar_events(request)


@router.post(
    "/ics",
    summary="The same calendar as an RFC 5545 .ics file",
    description="Same input as `POST /v1/calendar`. Returns `text/calendar`. Each event's "
    "UID hashes what the event is about but not its date, so importing a later run moves "
    "the existing entry instead of adding another.",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {"schema": {"type": "string"}}}}},
)
def calendar_ics(request: CalendarRequest) -> Response:
    return Response(
        content=to_ics(calendar_events(request)),
        media_type=ICS_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="releasegate.ics"'},
    )
