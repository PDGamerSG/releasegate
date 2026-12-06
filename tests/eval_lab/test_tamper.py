"""The Alpha benchmark checks the original text and each proposed corruption."""

from __future__ import annotations

from pathlib import Path

from eval.tamper import benchmark, main
from releasegate_core.evidence import Evidence


def test_benchmark_checks_all_alpha_citations(tmp_path: Path) -> None:
    report = tmp_path / "tamper.md"
    assert main(["--out", str(report)]) == 0
    text = report.read_text(encoding="utf-8")
    assert "976/976 tampered values stopped" in text
    assert "Original citations verified: 976/976" in text


def test_benchmark_lists_a_mutation_that_passes_and_an_unchecked_citation(tmp_path: Path) -> None:
    path = tmp_path / "schedule.xer"
    path.write_bytes(b"ERMHDR\n%T\tTASK\n%F\ttask_name\n%R\tSYNTHETIC 480 and 580\n%E\n")
    evidence = Evidence(
        doc_id="test-schedule",
        sha256="a" * 64,
        sheet="TASK",
        row=4,
        column="task_name",
        quote="480",
    )
    missing = evidence.model_copy(update={"sha256": "b" * 64})
    report, passed = benchmark([evidence, missing], {"a" * 64: path})
    assert passed is False
    assert "0/2 tampered values stopped" in report
    assert "'480' → '580' passed at schedule.xer" in report
    assert "'480' → '580' could not be checked" in report
