"""The evaluation runner runs the real pipeline on a split and scores what it returns.

These tests write their own throwaway keys under ``tmp_path``; they never read or change
the frozen keys in ``data/answer_keys``.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from eval.keys import KEY_SCHEMA, AnswerKey, key_path, write_key
from eval.run import main, markdown, run_split
from releasegate_core.enums import DecisionStatus

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "data" / "synthetic"


def _key(tmp_path: Path, expected: str) -> Path:
    keys = tmp_path / "keys"
    key = AnswerKey.model_validate(
        {
            "schema": KEY_SCHEMA,
            "synthetic": True,
            "project": "ALPHA",
            "package_tag": "UPS-1",
            "as_of": "2026-12-07",
            "expected_status": expected,
            "failing_rules": ["R5"],
            "handoff_role": "buyer",
            "rationale": "A throwaway key for the runner's own test.",
            "author": "test",
            "written_on": "2026-12-06",
            "documents": [{"path": "ALPHA/UPS-1/x.pdf", "sha256": "a" * 64}],
        }
    )
    write_key(keys, key)
    assert key_path(keys, "ALPHA", "UPS-1").is_file()
    return keys


def test_a_case_without_a_key_is_neither_right_nor_wrong(tmp_path: Path) -> None:
    report = run_split(
        "dev", documents=DOCUMENTS, keys=tmp_path / "none", projects=["ALPHA"], packages=["UPS-1"]
    )
    [case] = report.cases
    assert case.case_id == "ALPHA/UPS-1"
    assert case.expected_status is None
    assert case.correct is None
    assert case.false_ready is None
    assert report.keyed_cases == 0
    assert report.metrics is None
    assert case.citations_checked > 0
    assert case.citations_found == case.citations_checked, case.citations_missed
    assert report.citation_accuracy == 1.0
    assert "No case has a frozen answer key yet" in markdown(report)


def test_a_keyed_case_is_scored_and_a_false_ready_is_counted(tmp_path: Path) -> None:
    keys = _key(tmp_path, "blocked")
    report = run_split(
        "dev", documents=DOCUMENTS, keys=keys, projects=["ALPHA"], packages=["UPS-1"]
    )
    [case] = report.cases
    assert case.status is DecisionStatus.READY
    assert case.expected_status is DecisionStatus.BLOCKED
    assert case.correct is False
    assert case.false_ready is True
    assert report.metrics is not None
    assert report.metrics.false_ready == 1
    assert "## Against the answer keys" in markdown(report)


def test_the_command_writes_both_reports_and_fails_on_a_false_ready(tmp_path: Path) -> None:
    out = tmp_path / "reports"
    args = ["--split", "dev", "--project", "alpha", "--package", "UPS-1", "--out-dir", str(out)]
    assert main([*args, "--keys", str(tmp_path / "none")]) == 0
    saved = json.loads((out / "dev.json").read_text())
    assert saved["synthetic_data"] is True
    assert saved["cases"][0]["as_of"] == date(2026, 12, 7).isoformat()
    assert (out / "dev.md").read_text().startswith("# Evaluation run: dev split")
    assert saved["cases"][0]["envelopes"] == "dev/ALPHA/UPS-1.json"
    stored = json.loads((out / "dev" / "ALPHA" / "UPS-1.json").read_text())
    assert stored["synthetic_data"] is True
    assert stored["readiness"]["schema"] == "releasegate/1.0"
    assert stored["readiness"]["result"]["decision"]
    page = (out / "dev.html").read_text()
    assert '<a href="dev/ALPHA/UPS-1.json">ALPHA/UPS-1</a>' in page
    assert "[ALPHA/UPS-1](dev/ALPHA/UPS-1.json)" in (out / "dev.md").read_text()
    assert main([*args, "--keys", str(_key(tmp_path, "blocked"))]) == 1
    report = (out / "dev.md").read_text()
    assert "## Decisions that differ from the key" in report
    assert "returned ready, key blocked" in report
    assert '<tr class="miss">' in (out / "dev.html").read_text()


def test_the_held_out_split_runs_only_when_published(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--split", "held_out"])
    assert "sealed" in capsys.readouterr().err


def test_a_project_outside_the_split_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--split", "dev", "--project", "ZETA"])
    assert "not in the dev split" in capsys.readouterr().err
