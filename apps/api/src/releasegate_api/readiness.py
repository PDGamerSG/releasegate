"""Release readiness of one package over a records snapshot (``POST /v1/readiness``).

The route runs ``check_release_readiness`` (SPEC §5, tool 6) on a ``PackageRecords``
snapshot under the project's release policy from ``RG_POLICIES_DIR``, exactly as the
MCP tool does, and returns its ``releasegate/1.0`` envelope. It stores nothing and
calls no model. Reading stored records by package id is RG-064's
``POST /v1/packages/{id}/readiness``.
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
from releasegate_rules.readiness import check_release_readiness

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
    summary="Decide whether one package may be released to manufacture",
    description="Takes a `PackageRecords` snapshot of one package. Runs tools 2 to 5 and "
    "the release rules R1 to R10 under the project's policy and returns the "
    "`check_release_readiness` envelope: `blocked` lists every failing rule, "
    "`needs_human` names the role, evidence and question for each unresolved rule, "
    "`ready_partial` states the released scope, and `ready` appears only when every rule "
    "passes with cited evidence. `result.proof_trace` holds each rule's results.",
)
def readiness(
    records: PackageRecords, resources: Annotated[Resources, Depends(get_resources)]
) -> Envelope:
    policy = project_policy(resources.settings, records.project_id)
    try:
        return check_release_readiness(records, policy)
    except ValueError as error:
        raise ProblemError(422, "readiness-input", str(error)) from error
