"""The prompt registry: files, metadata, and the lock that forces a version bump."""

from __future__ import annotations

from pathlib import Path

import pytest

from releasegate_docai.llm.client import Task
from releasegate_docai.llm.prompts import (
    LOCK_NAME,
    PROMPTS_ROOT,
    PromptError,
    PromptRegistry,
    check,
    lock,
    main,
    parse_prompt,
    read_lock,
)

CLASSIFY = """---
id: classify
version: {version}
task: classify
description: Decide which kind of project document a file is.
effort: low
max_tokens: 1024
---
{body}
"""


def write(root: Path, version: int = 1, body: str = "Return the document type.") -> Path:
    path = root / "classify.md"
    path.write_text(CLASSIFY.format(version=version, body=body), encoding="utf-8")
    return path


def test_a_prompt_file_gives_metadata_text_and_hash(tmp_path: Path) -> None:
    prompt = parse_prompt(write(tmp_path).read_bytes())
    assert prompt.id == "classify"
    assert prompt.version == 1
    assert prompt.meta.task is Task.CLASSIFY
    assert prompt.meta.effort == "low"
    assert prompt.meta.max_tokens == 1024
    assert prompt.text == "Return the document type."
    assert prompt.ref.version == "1"
    assert prompt.ref.hash == prompt.sha256


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("Return the type.\n", "must start with"),
        ("---\nid: classify\n", "not closed"),
        ("---\nid: classify\nversion: 1\n---\nBody\n", "invalid front matter"),
        (CLASSIFY.format(version=1, body=""), "no prompt text"),
        (CLASSIFY.format(version=0, body="x"), "invalid front matter"),
    ],
)
def test_a_malformed_prompt_is_refused(content: str, message: str) -> None:
    with pytest.raises(PromptError, match=message):
        parse_prompt(content.encode())


def test_a_file_must_be_named_after_its_prompt(tmp_path: Path) -> None:
    write(tmp_path).rename(tmp_path / "classifier.md")
    assert "name it classify.md" in check(tmp_path)[0]


def test_an_unlocked_prompt_fails_the_check_until_locked(tmp_path: Path) -> None:
    write(tmp_path)
    assert check(tmp_path) == ["classify v1 is not locked; run 'lock'"]
    assert lock(tmp_path) == ["classify v1"]
    assert check(tmp_path) == []


def test_editing_a_released_prompt_without_a_new_version_fails(tmp_path: Path) -> None:
    write(tmp_path)
    lock(tmp_path)
    write(tmp_path, body="Return the document type and nothing else.")
    assert check(tmp_path) == [
        "classify v1 changed after release; raise its version and run 'lock'"
    ]
    with pytest.raises(PromptError, match="changed after release"):
        lock(tmp_path)


def test_raising_the_version_releases_the_edit_and_keeps_history(tmp_path: Path) -> None:
    write(tmp_path)
    lock(tmp_path)
    write(tmp_path, version=2, body="Return the document type and nothing else.")
    assert lock(tmp_path) == ["classify v2"]
    assert set(read_lock(tmp_path / LOCK_NAME)) == {("classify", 1), ("classify", 2)}
    assert check(tmp_path) == []


def test_a_version_cannot_go_backwards(tmp_path: Path) -> None:
    write(tmp_path, version=3)
    lock(tmp_path)
    write(tmp_path, version=2, body="Older wording.")
    assert check(tmp_path) == ["classify v2 is not above the released v3"]
    with pytest.raises(PromptError, match="not above the released v3"):
        lock(tmp_path)


def test_a_damaged_lock_file_is_reported(tmp_path: Path) -> None:
    write(tmp_path)
    (tmp_path / LOCK_NAME).write_text("classify one abc\n", encoding="utf-8")
    assert "is not an '<id> <version> <sha256>' line" in check(tmp_path)[0]


def test_the_registry_serves_only_checked_prompts(tmp_path: Path) -> None:
    write(tmp_path)
    with pytest.raises(PromptError, match="not locked"):
        PromptRegistry(tmp_path)
    lock(tmp_path)
    registry = PromptRegistry(tmp_path)
    assert registry.ids() == ["classify"]
    assert registry.get("classify").version == 1
    with pytest.raises(PromptError, match="no prompt extract"):
        registry.get("extract")


def test_the_registry_root_can_come_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path)
    lock(tmp_path)
    monkeypatch.setenv("RG_PROMPT_DIR", str(tmp_path))
    assert PromptRegistry().root == tmp_path


def test_the_command_line_checks_and_locks(tmp_path: Path) -> None:
    write(tmp_path)
    said: list[str] = []
    assert main(["check", "--root", str(tmp_path)], said.append) == 1
    assert main(["lock", "--root", str(tmp_path)], said.append) == 0
    assert main(["check", "--root", str(tmp_path)], said.append) == 0
    assert said[-1] == "0 problems"


def test_the_committed_prompts_are_all_locked() -> None:
    """CI fails here when a prompt is edited without a new version."""
    assert check(PROMPTS_ROOT) == []
