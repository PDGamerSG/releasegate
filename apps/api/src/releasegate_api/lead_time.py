"""Lead-time ranges from past quotes (``POST /v1/lead-time``, RG-208).

The route pools the quotes in package records that ``ingest_documents`` already
returned, for any packages of any projects, and returns what suppliers quoted by
equipment type and basis. Nothing is stored and no model is called.
"""

from __future__ import annotations

from fastapi import APIRouter

from releasegate_api.problems import ProblemError
from releasegate_core.lead_time import LeadTimeRequest, LeadTimeResult
from releasegate_schedule.lead_time import LeadTimeInputError, estimate_lead_time

router = APIRouter(prefix="/lead-time", tags=["schedule"])


@router.post(
    "",
    summary="Lead-time ranges by equipment type, from past supplier quotes",
    description="Takes up to 200 package records exactly as `ingest_documents` returned "
    "them (`result.records`). One quote counts per package. Quotes are pooled only when "
    "they share the equipment type, the event that starts the lead-time clock and the "
    "kind of week; a quote that does not state its basis is listed in `skipped`. Each "
    "range gives `shortest`, `typical_low`, `typical_high`, `plan_for` and `longest`, and "
    "each is a value a cited quote prints. Fewer than five quotes on a basis give "
    "`needs_human`, no number and a hand-off. With `target`, that package's own quote is "
    "compared with the others and never pooled with them; a quote shorter than nine in "
    "ten past quotes gets a hand-off to the buyer. The release window always uses the "
    "package's own quote.",
)
def lead_time(request: LeadTimeRequest) -> LeadTimeResult:
    try:
        return estimate_lead_time(request)
    except LeadTimeInputError as error:
        raise ProblemError(422, "lead-time-input", str(error)) from error
