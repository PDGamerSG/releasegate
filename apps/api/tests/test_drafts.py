"""POST /v1/drafts: drafts from a package's envelopes, refused inputs, and no network."""

from __future__ import annotations

import hashlib
import socket
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from releasegate_core.enums import EnvelopeStatus, Role, RuleStatus, ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence, Finding, Handoff
from releasegate_core.ids import IdPrefix, new_id


def cite(quote: str, doc_id: str, page: int) -> Evidence:
    sha = hashlib.sha256(doc_id.encode()).hexdigest()
    return Evidence(doc_id=doc_id, sha256=sha, page=page, quote=quote)


def mismatch(package: str = "SWGR-A") -> dict[str, Any]:
    """Tool 3 on synthetic SWGR-A: the PO asks for 4000 A, the submittal shows 3200 A."""
    handoff = Handoff(
        role=Role.ENGINEER_OF_RECORD,
        reason="Configuration changed after approval: main bus ampacity",
        evidence_needed="an approved resubmittal covering the PO Rev 3 configuration",
        rule="R5",
    )
    envelope = Envelope(
        tool=ToolName.MATCH_CONFIGURATION,
        run_id=new_id(IdPrefix.RUN),
        as_of=datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
        project_id="ALPHA",
        package_id=package,
        synthetic_data=True,
        status=EnvelopeStatus.OK,
        confidence=1.0,
        summary="one mismatch",
        findings=[
            Finding(
                rule="configuration.main_bus_ampacity",
                status=RuleStatus.FAIL,
                detail="Main bus ampacity mismatch: PO Rev 3 = 4000 A; "
                "approved submittal Rev B = 3200 A",
                evidence=[
                    cite("4000 A", "po-alpha-1001-r3", 2),
                    cite("3200 A", "sub-swgr-a-b", 4),
                ],
            )
        ],
        handoff=handoff,
        handoffs=[handoff],
    )
    return envelope.model_dump(mode="json")


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a network call was attempted while drafting")


def test_drafts_come_back_in_a_draft_actions_envelope(client: TestClient) -> None:
    response = client.post("/v1/drafts", json={"envelopes": [mismatch()]})
    assert response.status_code == 200
    body = response.json()
    assert body["schema"] == "releasegate/1.0"
    assert body["tool"] == "draft_actions"
    assert body["status"] == "ok"
    drafts = body["result"]["drafts"]
    assert [(d["kind"], d["to_role"]) for d in drafts] == [
        ("resubmittal_request", "supplier"),
        ("approval_request", "engineer_of_record"),
    ]
    assert all(d["status"] == "draft" for d in drafts)
    assert [c["quote"] for c in drafts[0]["citations"]] == ["4000 A", "3200 A"]


def test_drafting_over_rest_opens_no_connection(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket.socket, "sendto", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)
    response = client.post("/v1/drafts", json={"envelopes": [mismatch()]})
    assert response.status_code == 200
    assert response.json()["result"]["drafts"]


def test_two_packages_are_a_draft_input_problem(client: TestClient) -> None:
    response = client.post(
        "/v1/drafts", json={"envelopes": [mismatch(), mismatch(package="SWGR-B")]}
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["type"].endswith("/draft-input")
    assert "same project and package" in problem["detail"]


def test_a_ready_verdict_without_its_rules_is_invalid_input(client: TestClient) -> None:
    forged = dict(
        mismatch(),
        tool="check_release_readiness",
        status="ready",
        findings=[],
        handoff=None,
        handoffs=[],
    )
    response = client.post("/v1/drafts", json={"envelopes": [forged]})
    assert response.status_code == 422
    assert response.json()["errors"]


def test_an_empty_request_is_invalid_input(client: TestClient) -> None:
    assert client.post("/v1/drafts", json={"envelopes": []}).status_code == 422


def test_the_route_is_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/v1/drafts"]
