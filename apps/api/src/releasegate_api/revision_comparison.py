"""Cited differences between two controlling-record snapshots."""

from typing import Annotated

from fastapi import APIRouter, Depends

from releasegate_actions.revision_comparison import RevisionComparisonError, compare_revisions
from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_core.revision_comparison import RevisionComparison, RevisionComparisonRequest

router = APIRouter(prefix="/revision-comparison", tags=["revision-comparison"])


@router.post("", summary="Compare two cited revision snapshots for one package")
def revision_comparison(
    request: RevisionComparisonRequest,
    resources: Annotated[Resources, Depends(get_resources)],
) -> RevisionComparison:
    """Show changed and unknown observations. Enable with `RG_REVISION_COMPARISON_ENABLED=true`."""
    if not resources.settings.revision_comparison_enabled:
        raise ProblemError(404, "not-found", "Revision comparison is disabled.")
    try:
        return compare_revisions(request)
    except RevisionComparisonError as exc:
        raise ProblemError(422, "revision-comparison-input", str(exc)) from exc
