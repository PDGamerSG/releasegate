from __future__ import annotations

import ast
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from eval import author
from eval.keys import key_path, load_key
from releasegate_core.enums import DecisionStatus, Role, RuleId

ROOT = Path(__file__).resolve().parents[2]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"


@pytest.fixture
def documents(tmp_path: Path) -> Path:
    """A documents root holding only Alpha's uploads: no scenario or label files exist."""
    root = tmp_path / "uploads"
    shutil.copytree(ALPHA, root / "ALPHA")
    return root


def _run(argv: list[str], answers: list[str] | None = None) -> tuple[int, list[str]]:
    said: list[str] = []
    queue: Iterator[str] = iter(answers or [])
    code = author.main(argv, ask=lambda _prompt: next(queue), say=said.append)
    return code, said


def _base(documents: Path, keys: Path, tag: str = "SWGR-A") -> list[str]:
    return [
        "--documents", str(documents), "--project", "ALPHA", "--tag", tag,
        "--author", "author-b", "--keys", str(keys), "--written-on", "2026-12-04",
    ]  # fmt: skip


def test_a_key_is_written_from_the_command_line(documents: Path, tmp_path: Path) -> None:
    keys = tmp_path / "keys"
    argv = [
        *_base(documents, keys),
        "--status", "blocked", "--failing", "R5", "--unresolved", "", "--role", "buyer",
        "--earliest", "2027-01-04", "--latest", "2027-01-08",
        "--rationale", "PO Rev 3 changes the main bus after approval.", "--no-input",
    ]  # fmt: skip
    code, said = _run(argv)
    assert code == 0, said
    key = load_key(key_path(keys, "ALPHA", "SWGR-A"))
    assert key.expected_status is DecisionStatus.BLOCKED
    assert key.failing_rules == [RuleId.R5]
    assert key.handoff_role is Role.BUYER
    assert key.as_of.isoformat() == "2026-12-07"
    paths = [d.path for d in key.documents]
    assert paths[0].startswith("ALPHA/SWGR-A/")
    assert any(p.startswith("ALPHA/project/") for p in paths)
    assert not any(p.startswith("ALPHA/XFMR-2/") for p in paths)
    assert "ALPHA/SWGR-A/" in said[0] or "SWGR-A" in said[0]


def test_missing_fields_are_asked_for_and_bad_answers_asked_again(
    documents: Path, tmp_path: Path
) -> None:
    keys = tmp_path / "keys"
    answers = ["probably", "needs_human", "", "R8", "nobody", "buyer", "", "Basis unstated."]
    code, said = _run(_base(documents, keys, "XFMR-2"), answers)
    assert code == 0, said
    key = load_key(key_path(keys, "ALPHA", "XFMR-2"))
    assert key.expected_status is DecisionStatus.NEEDS_HUMAN
    assert key.unresolved_rules == [RuleId.R8]
    assert key.release_date_range is None
    assert any("'probably' is not valid" in line for line in said)
    assert any("'nobody' is not valid" in line for line in said)


def test_without_input_a_missing_field_is_an_error(documents: Path, tmp_path: Path) -> None:
    code, said = _run([*_base(documents, tmp_path / "keys"), "--no-input"])
    assert code == 2
    assert said[-1] == "error: --status is required with --no-input"


def test_an_inconsistent_key_is_refused(documents: Path, tmp_path: Path) -> None:
    argv = [
        *_base(documents, tmp_path / "keys"),
        "--status", "ready", "--failing", "R5", "--unresolved", "", "--role", "",
        "--earliest", "", "--rationale", "x", "--no-input",
    ]  # fmt: skip
    code, said = _run(argv)
    assert code == 2
    assert "no failing or unresolved rules" in said[-1]


def test_unknown_cases_and_label_folders_are_refused(documents: Path, tmp_path: Path) -> None:
    code, said = _run([*_base(documents, tmp_path / "keys", "PDU-9"), "--no-input"])
    assert code == 2
    assert said[-1] == "error: project ALPHA has no package PDU-9"
    labels = tmp_path / "labels"
    shutil.copytree(documents, labels)
    code, said = _run([*_base(labels, tmp_path / "keys"), "--no-input"])
    assert code == 2
    assert "is not a documents folder" in said[-1]


def test_an_existing_key_is_kept_unless_replaced(documents: Path, tmp_path: Path) -> None:
    keys = tmp_path / "keys"
    argv = [
        *_base(documents, keys, "GEN-1"),
        "--status", "blocked", "--failing", "R10", "--unresolved", "", "--role", "scheduler",
        "--earliest", "", "--rationale", "Window closed.", "--no-input",
    ]  # fmt: skip
    assert _run(argv)[0] == 0
    code, said = _run(argv)
    assert code == 2
    assert "pass --replace" in said[-1]
    assert _run([*argv, "--replace"])[0] == 0


def test_emails_can_be_printed_inline(documents: Path, tmp_path: Path) -> None:
    argv = [*_base(documents, tmp_path / "keys", "SWBD-1"), "--print-emails", "--no-input"]
    _, said = _run(argv)
    printed = [line for line in said if line.startswith("\n--- SWBD-1/")]
    assert printed
    assert "Subject:" in printed[0]


def test_the_authoring_tool_never_imports_the_generator() -> None:
    source = (ROOT / "eval" / "author.py").read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
    assert "releasegate_synth" not in imported
