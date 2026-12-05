from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_core.enums import EnvelopeStatus, Role, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Handoff
from releasegate_core.ids import IdPrefix, new_id

from .conftest import make_settings

ROUTE = "/v1/revision-comparison"


def snapshots() -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for day in (1, 2):
        as_of = datetime(2026, 12, day, tzinfo=UTC)
        envelope = Envelope(
            tool=ToolName.RESOLVE_CONTROLLING_RECORDS,
            run_id=new_id(IdPrefix.RUN),
            as_of=as_of,
            project_id="ALPHA",
            package_id="SWGR-A",
            synthetic_data=True,
            status=EnvelopeStatus.NEEDS_HUMAN,
            confidence=0.0,
            summary="No revisions on file.",
            handoff=Handoff(
                role=Role.DOCUMENT_CONTROLLER,
                reason="No submittal is on file.",
                evidence_needed="The submittal and the review stamp.",
            ),
            result={
                "project_id": "ALPHA",
                "package_id": "SWGR-A",
                "as_of": as_of.isoformat(),
                "po": {"status": "missing", "latest": None, "controlling": None},
                "submittal": {"status": "missing", "latest": None, "reviewed": None},
            },
        )
        output.append(envelope.model_dump(mode="json"))
    return output


def test_endpoint_is_disabled_by_default(client: TestClient) -> None:
    assert client.post(ROUTE, json={"snapshots": snapshots()}).status_code == 404


def test_endpoint_preserves_unknowns_and_rejects_inconsistent_scope(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, revision_comparison_enabled=True)
    with TestClient(create_app(settings)) as client:
        inputs = snapshots()
        result = client.post(ROUTE, json={"snapshots": inputs})
        assert result.status_code == 200
        body = result.json()
        assert body["synthetic_data"] is True
        assert len(body["changes"]) == 4
        assert all(change["status"] == "unknown" for change in body["changes"])
        assert (
            body["after"]["handoffs"][0]["evidence_needed"] == "The submittal and the review stamp."
        )
        inputs[1]["result"]["project_id"] = "BETA"
        assert client.post(ROUTE, json={"snapshots": inputs}).status_code == 422
