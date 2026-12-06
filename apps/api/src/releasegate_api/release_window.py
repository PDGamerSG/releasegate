"""The release window (``POST /v1/release-window``, SPEC §5 tool 7).

The route runs ``compute_release_window`` on one package snapshot with the project's
release policy from ``RG_POLICIES_DIR`` and returns its ``releasegate/1.0`` envelope.
The policy is loaded exactly as ``POST /v1/readiness`` loads it. Nothing is stored and
no model is called. Until stored records exist (RG-064), the caller sends the
``PackageRecords`` snapshot, the same input the MCP tool takes.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from releasegate_api.problems import ProblemError
from releasegate_api.readiness import project_policy
from releasegate_api.resources import Resources, get_resources
from releasegate_core.envelope import Envelope
from releasegate_core.release_window import ReleaseWindowRequest
from releasegate_schedule.window import WindowInputError, compute_release_window

router = APIRouter(prefix="/release-window", tags=["schedule"])


@router.post(
    "",
    summary="Compute one package's latest safe release date",
    description="Takes a `PackageRecords` snapshot and, optionally, the package's "
    "`check_release_readiness` envelope. Returns a `compute_release_window` envelope whose "
    "`result` gives `latest_release` and `optimistic_release`, `slack_days` from the "
    "snapshot's `as_of` (negative when the window has closed), the binding event, the "
    "package's schedule float and delay cost, and every input with its source. Policy "
    "defaults are cited as assumptions. A quote with no clear clock basis or week type "
    "gives `needs_human` with the question for the supplier.",
)
def release_window(
    request: ReleaseWindowRequest, resources: Annotated[Resources, Depends(get_resources)]
) -> Envelope:
    policy = project_policy(resources.settings, request.records.project_id)
    try:
        return compute_release_window(request.records, policy, readiness=request.readiness)
    except WindowInputError as error:
        raise ProblemError(422, "release-window-input", str(error)) from error
