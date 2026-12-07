"""The assess_package tool: from a package's files to its release decision in one call."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_mcp.server import build_server

from .conftest import SWGR_A, SYNTHETIC, b64, call, error_text, make_settings

PROJECT = SYNTHETIC / "ALPHA" / "project"


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _files(*leave_out: str, package: str = "SWGR-A") -> list[dict[str, str]]:
    paths: list[Path] = sorted(PROJECT.iterdir()) + sorted((SWGR_A.parent / package).iterdir())
    return [
        {"file_name": p.name, "content_base64": b64(p)}
        for p in paths
        if not any(part in p.name for part in leave_out)
    ]


def _arguments(files: list[dict[str, str]], **extra: Any) -> dict[str, Any]:
    return {
        "project_id": "ALPHA",
        "package_id": "SWGR-A",
        "as_of": "2026-12-07T03:30:00Z",
        "files": files,
        "synthetic_data": True,
        **extra,
    }


def test_a_package_that_matches_its_approval_is_decided_in_one_call(server: MCPServer) -> None:
    result = call(server, "assess_package", _arguments(_files("rev3")))
    assert not result.is_error, result.content
    out = result.structured_content
    assert out is not None
    assert out["decision"] == "ready"
    assert out["readiness"]["tool"] == "check_release_readiness"
    assert out["configuration"]["tool"] == "match_configuration"
    assert out["window"]["tool"] == "compute_release_window"
    assert out["drafts"]["tool"] == "draft_actions"
    assert out["model_cost_usd"] == 0
    assert "records" not in out


def test_without_the_review_it_hands_off_to_a_person(server: MCPServer) -> None:
    out = call(
        server, "assess_package", _arguments(_files("rev3", "reviewed", "RT-SWGR"))
    ).structured_content
    assert out is not None
    assert out["decision"] == "needs_human"
    assert out["readiness"]["handoffs"]


def test_owner_furnished_assessment_requires_owner_approval(server: MCPServer) -> None:
    result = call(server, "assess_package", _arguments(_files("rev3"), owner_furnished=True))
    assert not result.is_error, result.content
    out = result.structured_content
    assert out is not None
    assert out["decision"] == "blocked"
    assert any(f["code"] == "R6.role_missing" for f in out["readiness"]["findings"])


def test_a_project_with_no_policy_is_refused(server: MCPServer) -> None:
    result = call(server, "assess_package", _arguments(_files("rev3"), project_id="OMEGA"))
    assert "No release policy" in error_text(result)


def test_as_of_needs_a_zone(server: MCPServer) -> None:
    result = call(server, "assess_package", _arguments(_files("rev3"), as_of="2026-12-07T03:30:00"))
    assert "time zone" in error_text(result)


@pytest.mark.parametrize("alter_quote", [False, True], ids=["authentic", "altered"])
def test_mcp_drafts_withhold_release_from_supplied_envelopes(
    server: MCPServer, alter_quote: bool
) -> None:
    assessment = call(
        server,
        "assess_package",
        _arguments(
            _files("_scanned", package="UPS-1"), package_id="UPS-1", as_of="2026-08-12T12:00:00Z"
        ),
    )
    assert not assessment.is_error, assessment.content
    body = assessment.structured_content
    assert body is not None
    assert body["decision"] == "ready"
    assert body["window"]["status"] == "ok"
    assert any(d["kind"] == "release_letter" for d in body["drafts"]["result"]["drafts"])
    readiness = body["readiness"]
    if alter_quote:
        readiness["findings"][0]["evidence"][0]["quote"] = "Invented synthetic quote"

    result = call(server, "draft_actions", {"envelopes": [readiness, body["window"]]})

    assert not result.is_error, result.content
    out = result.structured_content
    assert out is not None
    assert all(d["kind"] != "release_letter" for d in out["result"]["drafts"])
    assert "Invented synthetic quote" not in str(out)
    assert "only by assess_package" in out["result"]["withheld"][0]
    assert out["handoff"]["role"] == "buyer"
