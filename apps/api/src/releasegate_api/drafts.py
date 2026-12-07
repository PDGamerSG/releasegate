"""Draft resubmittal and approval requests and RFIs from supplied envelopes (``/v1/drafts``).

The route runs ``draft_actions`` (SPEC §5, tool 9) on one package's specialist outputs
and returns its ``releasegate/1.0`` envelope. Drafts are text for a person to review,
edit and send. Nothing here can send them: the route stores nothing, calls no model and
opens no connection.
"""

from __future__ import annotations

from fastapi import APIRouter

from releasegate_actions.engine import DraftInputError, draft_actions
from releasegate_api.problems import ProblemError
from releasegate_core.drafts import DraftRequest
from releasegate_core.envelope import Envelope

router = APIRouter(prefix="/drafts", tags=["drafts"])


@router.post(
    "",
    summary="Draft the letters and requests one package's results call for",
    description="Takes `releasegate/1.0` envelopes from tools 2 to 8 for one project and "
    "package. Returns a `draft_actions` envelope whose `result.drafts` are a resubmittal "
    "request for each failing configuration or disposition check, approval requests and "
    "RFIs for each hand-off, and a release letter only from a ready verdict with nothing "
    "open. Every point cites its sources. Nothing is sent.",
)
def create_drafts(request: DraftRequest) -> Envelope:
    """Draft requests from supplied envelopes. Release letters come from file assessment."""
    try:
        return draft_actions(request)
    except DraftInputError as error:
        raise ProblemError(422, "draft-input", str(error)) from error
