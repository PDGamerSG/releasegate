"""The batch engine run and the web snapshot, on synthetic Project Alpha.

Expectations here are read from the Alpha documents themselves, never from
data/answer_keys or eval.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from releasegate_core.enums import EnvelopeStatus, ToolName
from releasegate_worker.__main__ import main
from releasegate_worker.batch import package_folders, run_project
from releasegate_worker.web_export import _cell, _unquoted, web_snapshot

ROOT = Path(__file__).resolve().parents[3]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
POLICIES = ROOT / "policies"
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


def test_package_folders_leave_out_the_shared_project_folder() -> None:
    names = [p.name for p in package_folders(ALPHA)]
    assert "project" not in names
    assert names == sorted(names)
    assert {"GEN-1", "SWGR-A"} <= set(names)


def test_a_package_run_returns_every_envelope_and_a_ranking() -> None:
    run = run_project(ALPHA, AS_OF, policies_dir=POLICIES, packages=["gen-1"])
    assert run.project_id == "ALPHA"
    assert run.synthetic_data is True
    [package] = run.packages
    assert package.package_id == "GEN-1"
    assert package.readiness.tool is ToolName.CHECK_RELEASE_READINESS
    assert package.configuration.tool is ToolName.MATCH_CONFIGURATION
    assert package.window is not None
    assert package.window.tool is ToolName.COMPUTE_RELEASE_WINDOW
    assert package.files
    assert all(f.doc_id.startswith("doc_") for f in package.files)
    assert run.priority is not None
    [row] = run.priority.result["rows"]  # type: ignore[index]
    assert row["package_id"] == "GEN-1"
    # GEN-1's note was closed by the engineer of record, so nothing holds it.
    assert package.readiness.status is EnvelopeStatus.READY


def test_the_web_snapshot_indexes_every_cited_document(tmp_path: Path) -> None:
    run = run_project(ALPHA, AS_OF, policies_dir=POLICIES, packages=["GEN-1"])
    snapshot = web_snapshot(run, ALPHA, tmp_path / "evidence")
    [package] = snapshot["packages"]
    assert set(package["readiness"]["result"]) <= {"decision", "input_hash", "policy_source"}
    documents = {d["doc_id"]: d for d in snapshot["documents"]}
    names = {f.doc_id: f.file_name for f in run.packages[0].files}
    viewable = (".pdf", ".eml", ".msg", ".xlsx", ".csv")
    cited = {
        e["doc_id"]
        for f in package["readiness"]["findings"]
        for e in f.get("evidence") or []
        if e.get("kind") == "document" and names[e["doc_id"]].lower().endswith(viewable)
    }
    assert cited
    assert cited <= set(documents)
    pdfs = [d for d in documents.values() if d["kind"] == "pdf"]
    assert pdfs
    for doc in pdfs:
        for url in doc["images"].values():
            assert (tmp_path / "evidence" / url.removeprefix("/evidence/")).is_file()
    sheets = [d for d in documents.values() if d["kind"] == "sheet"]
    assert sheets
    assert sheets[0]["header"][0] == "Name"
    start = sheets[0]["header"].index("Effective from")
    assert {r["cells"][start] for r in sheets[0]["rows"]} == {"2026-03-16"}


def test_the_command_writes_the_snapshot_and_its_document_index(tmp_path: Path) -> None:
    out = tmp_path / "alpha.json"
    code = main(
        [
            "web-export",
            str(ALPHA),
            "--as-of",
            "2026-12-07",
            "--policies-dir",
            str(POLICIES),
            "--package",
            "UPS-1",
            "--out",
            str(out),
            "--image-dir",
            str(tmp_path / "evidence"),
        ]
    )
    assert code == 0
    snapshot = json.loads(out.read_text())
    index = json.loads((tmp_path / "alpha-documents.json").read_text())
    assert "documents" not in snapshot
    assert index["synthetic_data"] is True
    assert index["documents"]
    assert [p["package_id"] for p in snapshot["packages"]] == ["UPS-1"]


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (None, ""),
        (datetime(2026, 3, 16), "2026-03-16"),
        (datetime(2026, 3, 16, 9, 30), "2026-03-16T09:30:00"),
        (date(2026, 3, 16), "2026-03-16"),
        (" Y ", "Y"),
        (5000000, "5000000"),
    ],
)
def test_spreadsheet_cells_are_written_as_people_read_them(value: object, text: str) -> None:
    assert _cell(value) == text


def test_quoted_mail_drops_marks_and_attribution() -> None:
    quoted = "On Thu, 20 Aug 2026 at 14:30, N <n@example> wrote:\n> Please confirm.\n>> Earlier."
    assert _unquoted(quoted) == "Please confirm.\nEarlier."
