"""The package tools return the envelope their library functions build, unchanged."""

from __future__ import annotations

import hashlib
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from mcp.server import MCPServer

from releasegate_core.enums import PackageType
from releasegate_core.ids import IdPrefix, content_id, new_id
from releasegate_core.policy import load_policy
from releasegate_core.records import PackageRecords, PoRevision
from releasegate_docai.extract.po import read_purchase_order
from releasegate_mcp.server import build_server
from releasegate_rules.controlling import controlling_envelope, resolve_controlling_records

from .conftest import POLICIES, SWGR_A, call, error_text, make_settings

PACKAGE_TOOLS = (
    "resolve_controlling_records",
    "match_configuration",
    "check_authority",
    "track_review_notes",
)
RUN_FIELDS = {"run_id", "timing_ms"}


def _po_chain() -> list[PoRevision]:
    chain: list[PoRevision] = []
    for path in sorted(SWGR_A.glob("PO-ALPHA-1001_rev*.pdf")):
        data = path.read_bytes()
        sha256 = hashlib.sha256(data).hexdigest()
        read = read_purchase_order(
            data, doc_id=content_id(sha256), sha256=sha256, package_type=PackageType.SWITCHGEAR
        )
        assert read.record is not None
        chain.append(read.record)
    return chain


@pytest.fixture(scope="module")
def records() -> PackageRecords:
    """SWGR-A as of 4 Dec 2026 with its four PO revisions and no submittal yet."""
    return PackageRecords(
        project_id="ALPHA",
        package_id="SWGR-A",
        package_type=PackageType.SWITCHGEAR,
        as_of=datetime(2026, 12, 4, 4, 30, tzinfo=UTC),
        synthetic_data=True,
        po_revisions=_po_chain(),
    )


@pytest.fixture(scope="module")
def server() -> MCPServer:
    return build_server(make_settings())


def _args(records: PackageRecords) -> dict[str, Any]:
    return {"records": records.model_dump(mode="json", by_alias=True)}


def test_resolve_matches_the_library_envelope(server: MCPServer, records: PackageRecords) -> None:
    result = call(server, "resolve_controlling_records", _args(records))
    served = result.structured_content
    assert served is not None
    assert not result.is_error
    policy = load_policy(POLICIES / "alpha.yaml", relative_to=POLICIES.parent)
    direct = controlling_envelope(
        resolve_controlling_records(records, policy),
        run_id=new_id(IdPrefix.RUN),
        synthetic_data=True,
    ).model_dump(mode="json", by_alias=True)
    assert {k: v for k, v in served.items() if k not in RUN_FIELDS} == {
        k: v for k, v in direct.items() if k not in RUN_FIELDS
    }
    assert served["schema"] == "releasegate/1.0"
    assert served["run_id"].startswith("run_")


@pytest.mark.parametrize("tool", PACKAGE_TOOLS)
def test_missing_submittal_hands_off_and_is_never_ready(
    server: MCPServer, records: PackageRecords, tool: str
) -> None:
    out = call(server, tool, _args(records)).structured_content
    assert out is not None
    assert out["status"] == "needs_human"
    assert out["status"] != "ready"
    assert out["handoff"]["role"]
    assert out["handoff"]["evidence_needed"]
    assert out["synthetic_data"] is True


def test_controlling_po_is_the_latest_executed_revision(
    server: MCPServer, records: PackageRecords
) -> None:
    out = call(server, "resolve_controlling_records", _args(records)).structured_content
    assert out is not None
    po = next(f for f in out["findings"] if f["rule"] == "controlling_po")
    assert po["status"] == "pass"
    assert "PO-ALPHA-1001" in po["detail"]
    assert all(e["quote"] for e in po["evidence"])


def test_a_project_without_a_policy_is_refused(server: MCPServer, records: PackageRecords) -> None:
    other = records.model_copy(update={"project_id": "OMEGA"})
    text = error_text(call(server, "check_authority", _args(other)))
    assert "No release policy for project 'OMEGA'" in text


def test_a_policy_filed_under_the_wrong_project_is_refused(
    tmp_path: Path, records: PackageRecords
) -> None:
    shutil.copy(POLICIES / "alpha.yaml", tmp_path / "beta.yaml")
    server = build_server(make_settings(policies_dir=tmp_path))
    other = records.model_copy(update={"project_id": "BETA"})
    text = error_text(call(server, "resolve_controlling_records", _args(other)))
    assert "is for project ALPHA" in text


def test_a_project_id_with_a_path_in_it_is_refused(
    server: MCPServer, records: PackageRecords
) -> None:
    other = records.model_copy(update={"project_id": "../ALPHA"})
    assert "is not a project id" in error_text(call(server, "match_configuration", _args(other)))


def test_records_that_break_the_schema_are_refused(server: MCPServer) -> None:
    result = call(server, "track_review_notes", {"records": {"project_id": "ALPHA"}})
    assert result.is_error
