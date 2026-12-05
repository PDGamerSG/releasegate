"""views_export writes the weekly brief and one printable packet per readiness verdict."""

from __future__ import annotations

import json
from pathlib import Path

from releasegate_actions.views_export import main
from releasegate_core.envelope import Envelope
from releasegate_core.snapshot import snapshot_hash

from .conftest import configuration_mismatch, ready_verdict


def _source(tmp_path: Path, *packages: tuple[str, list[Envelope]]) -> Path:
    path = tmp_path / "envelopes.json"
    entries = [
        {
            "project_id": "ALPHA",
            "package_id": package,
            "envelopes": [e.model_dump(mode="json") for e in envelopes],
        }
        for package, envelopes in packages
    ]
    path.write_text(json.dumps({"packages": entries}), encoding="utf-8")
    return path


def test_each_verdict_gets_a_packet_and_the_brief_covers_it(
    tmp_path: Path, no_network: None
) -> None:
    verdict = ready_verdict(partial=True, package="SWGR-B")
    source = _source(
        tmp_path,
        ("SWGR-B", [verdict]),
        ("SWGR-A", [configuration_mismatch()]),
    )
    out = tmp_path / "out"
    assert main([str(source), "--brief", str(out / "brief.json"), "--evidence-dir", str(out)]) == 0

    (entry,) = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert entry["package_id"] == "SWGR-B"
    assert entry["status"] == "ready_partial"
    assert entry["verdict_sha256"] == snapshot_hash(verdict)
    page = (out / entry["file"]).read_text(encoding="utf-8")
    assert entry["verdict_sha256"] in page
    assert not (out / "ALPHA-SWGR-A.html").exists()

    snapshot = json.loads((out / "brief.json").read_text(encoding="utf-8"))
    assert [p["package_id"] for p in snapshot["brief"]["packages"]] == ["SWGR-B"]
    assert "SYNTHETIC DATA" in snapshot["text"]


def test_an_unreadable_file_is_reported_not_written(tmp_path: Path) -> None:
    source = tmp_path / "broken.json"
    source.write_text("{", encoding="utf-8")
    assert main([str(source), "--evidence-dir", str(tmp_path / "out")]) == 1
    assert not (tmp_path / "out").exists()
