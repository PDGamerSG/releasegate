"""Release readiness of one package over a records snapshot (``POST /v1/readiness``).

Caller-supplied records cannot prove what was printed in their cited files. This
route returns a hand-off to submit the files to ``POST /v1/assess``, where the server
can ingest them and calculate a grounded readiness verdict.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_api.settings import ApiSettings
from releasegate_core.envelope import Envelope
from releasegate_core.policy import Policy, PolicyError, load_policy
from releasegate_core.records import PackageRecords
from releasegate_worker.readiness import unverified_readiness

router = APIRouter(prefix="/readiness", tags=["readiness"])


def project_policy(settings: ApiSettings, project_id: str) -> Policy:
    """The release policy of ``project_id`` from ``policies_dir``. Never a default."""
    key = project_id.strip().lower()
    if not key or not key.replace("-", "").replace("_", "").isalnum():
        raise ProblemError(422, "invalid-project", f"{project_id!r} is not a project id.")
    path = settings.policies_dir / f"{key}.yaml"
    if not path.is_file():
        raise ProblemError(
            404,
            "policy-not-found",
            f"No release policy for project {project_id!r} on this server, so its records "
            f"cannot be checked. A person must add policies/{key}.yaml.",
        )
    try:
        policy = load_policy(path, relative_to=settings.policies_dir.parent)
    except PolicyError as error:
        raise ProblemError(
            500, "policy-invalid", f"The policy for {project_id!r} is invalid: {error}"
        ) from error
    if policy.project_id != project_id.strip().upper():
        raise ProblemError(
            500,
            "policy-invalid",
            f"policies/{key}.yaml is for project {policy.project_id}, not {project_id!r}.",
        )
    return policy


@router.post(
    "",
    summary="Check whether a submitted readiness snapshot can be verified",
    description="Takes a caller-supplied `PackageRecords` snapshot and returns a "
    "`needs_human` envelope requesting the original files. Submit the files to "
    "`POST /v1/assess` for server-side ingestion and a readiness verdict.",
)
def readiness(
    records: PackageRecords, resources: Annotated[Resources, Depends(get_resources)]
) -> Envelope:
    policy = project_policy(resources.settings, records.project_id)
    try:
        return unverified_readiness(records, policy)
    except ValueError as error:
        raise ProblemError(422, "readiness-input", str(error)) from error
