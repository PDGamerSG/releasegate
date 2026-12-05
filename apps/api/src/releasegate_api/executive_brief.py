"""Structured and email-ready copies of the weekly release brief."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from releasegate_actions.executive_brief import BriefInputError, brief_text, executive_brief
from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_core.executive_brief import ExecutiveBrief, ExecutiveBriefRequest

router = APIRouter(prefix="/executive-brief", tags=["executive-brief"])


def _require_preview(resources: Annotated[Resources, Depends(get_resources)]) -> None:
    if not resources.settings.executive_brief_enabled:
        raise ProblemError(404, "not-found", "Executive briefing is disabled.")


@router.post("", dependencies=[Depends(_require_preview)], summary="Build a weekly release brief")
def weekly_brief(request: ExecutiveBriefRequest) -> ExecutiveBrief:
    """Enable the brief with `RG_EXECUTIVE_BRIEF_ENABLED=true`."""
    try:
        return executive_brief(request)
    except BriefInputError as exc:
        raise ProblemError(422, "executive-brief-input", str(exc)) from exc


@router.post(
    "/text",
    dependencies=[Depends(_require_preview)],
    response_class=PlainTextResponse,
    summary="Render the weekly release brief as email-ready plain text",
)
def weekly_brief_text(request: ExecutiveBriefRequest) -> str:
    return brief_text(weekly_brief(request))
