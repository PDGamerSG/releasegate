"""Release evidence as JSON and as a printable HTML document."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from releasegate_actions.release_evidence import (
    PacketInputError,
    printable_packet,
    release_evidence_packet,
)
from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_core.release_evidence import ReleaseEvidencePacket, ReleaseEvidenceRequest

router = APIRouter(prefix="/release-evidence", tags=["release-evidence"])


def _require_preview(resources: Annotated[Resources, Depends(get_resources)]) -> None:
    if not resources.settings.release_evidence_enabled:
        raise ProblemError(404, "not-found", "Release evidence packets are disabled.")


@router.post("", dependencies=[Depends(_require_preview)], summary="Index a verdict's evidence")
def evidence_packet(request: ReleaseEvidenceRequest) -> ReleaseEvidencePacket:
    """Enable with `RG_RELEASE_EVIDENCE_ENABLED=true`."""
    try:
        return release_evidence_packet(request)
    except PacketInputError as exc:
        raise ProblemError(422, "release-evidence-input", str(exc)) from exc


@router.post(
    "/print",
    dependencies=[Depends(_require_preview)],
    response_class=HTMLResponse,
    summary="Render the verdict and evidence for printing",
)
def evidence_packet_print(request: ReleaseEvidenceRequest) -> str:
    return printable_packet(evidence_packet(request))
