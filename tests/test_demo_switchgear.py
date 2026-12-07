"""The judge demo runs SWGR-A through the MCP server and gets the decisions it states."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_switchgear_demo_gets_every_decision_it_promises(tmp_path: Path) -> None:
    out = tmp_path / "demo.json"
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "demo_switchgear.py"), "--json", str(out)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "3/3 decisions as expected" in run.stdout
    assert "Provisional deadline 16 December 2026" in run.stdout
    results = json.loads(out.read_text(encoding="utf-8"))
    assert {k: v["decision"] for k, v in results.items()} == {
        "approved": "ready",
        "changed": "blocked",
        "unreviewed": "needs_human",
    }
    quotes = {
        e["quote"]
        for f in results["changed"]["readiness"]["findings"]
        if f["rule"] == "R5"
        for e in f["evidence"]
    }
    assert {"3200 A", "4000 A"} <= quotes
