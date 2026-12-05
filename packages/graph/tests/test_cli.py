from __future__ import annotations

import json
from pathlib import Path

import pytest

from releasegate_graph.__main__ import main

SYNTHETIC = Path(__file__).resolve().parents[3] / "data" / "synthetic"


def test_export_writes_an_index_and_one_file_per_project(tmp_path: Path) -> None:
    assert main(["export", str(SYNTHETIC), "--project", "ALPHA", "--out-dir", str(tmp_path)]) == 0
    index = json.loads((tmp_path / "index.json").read_text())
    assert index["schema"] == "releasegate-graph/1"
    assert [p["project"] for p in index["projects"]] == ["ALPHA"]
    assert index["projects"][0]["packages"] == [
        "GEN-1",
        "SWBD-1",
        "SWGR-A",
        "SWGR-B",
        "UPS-1",
        "XFMR-2",
    ]
    graph = json.loads((tmp_path / "ALPHA.json").read_text())
    assert len(graph["nodes"]) == index["projects"][0]["nodes"]
    vendors = [v["vendor_id"] for v in index["vendors"]]
    assert [c["vendor_id"] for c in index["scorecard"]] == vendors
    assert all(len(c["signals"]) == 6 for c in index["scorecard"])


def test_sync_without_a_database_says_so(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("RG_NEO4J_URI", "RG_NEO4J_HOST"):
        monkeypatch.delenv(name, raising=False)
    assert main(["sync", str(SYNTHETIC), "--project", "ALPHA"]) == 2
    assert "RG_NEO4J_URI" in capsys.readouterr().err
