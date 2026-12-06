"""Release priority across the portfolio (``POST /v1/priority``, SPEC §5 tool 8).

The route ranks readiness verdicts and release windows that the specialists already
returned, for any packages of any projects, and returns a ``rank_release_priority``
envelope. Nothing is stored and no model is called.
"""

from __future__ import annotations

from fastapi import APIRouter

from releasegate_api.problems import ProblemError
from releasegate_core.envelope import Envelope
from releasegate_core.priority import PriorityRequest
from releasegate_schedule.priority import PriorityInputError, rank_release_priority

router = APIRouter(prefix="/priority", tags=["schedule"])


@router.post(
    "",
    summary="Rank packages by what to chase first",
    description="Takes up to 400 `check_release_readiness` and `compute_release_window` "
    "envelopes, at most one of each per package. Returns a `rank_release_priority` "
    "envelope whose `result.rows` are sorted by SPEC §7.2: blocked with the window closed, "
    "blocked, needs_human, ready_partial, ready; then slack, schedule float (critical "
    "first) and cost of delay; ties by project and package id. Each row gives "
    "`next_action`, `owner_role`, `due_date` and evidence.",
)
def priority(request: PriorityRequest) -> Envelope:
    try:
        return rank_release_priority(request.envelopes)
    except PriorityInputError as error:
        raise ProblemError(422, "priority-input", str(error)) from error
