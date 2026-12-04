from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from eval.freeze import FREEZE_FILE_NAME, Lab, correct, freeze, main, read_freeze, verify
from eval.keys import AnswerKey, DocumentRef, dump_key, key_path, write_key
from releasegate_core.enums import DecisionStatus, Role, RuleId

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "data" / "synthetic"


def _documents(project: str, tag: str) -> list[DocumentRef]:
    manifest = json.loads((DOCUMENTS / project / "manifest.json").read_text(encoding="utf-8"))
    files: list[dict[str, Any]] = manifest["files"]
    return [
        DocumentRef(path=f"{project}/{f['path']}", sha256=f["sha256"])
        for f in files
        if f["path"].startswith(f"{tag}/")
    ]


def _key(project: str = "ALPHA", tag: str = "GEN-1", author: str = "author-a") -> AnswerKey:
    return AnswerKey(
        project=project,
        package_tag=tag,
        as_of=date(2026, 12, 7),
        expected_status=DecisionStatus.NEEDS_HUMAN,
        unresolved_rules=[RuleId.R10],
        handoff_role=Role.SCHEDULER,
        rationale="Test key.",
        author=author,
        written_on=date(2026, 12, 4),
        documents=_documents(project, tag),
    )


@pytest.fixture
def lab(tmp_path: Path) -> Lab:
    keys = tmp_path / "answer_keys"
    keys.mkdir()
    return Lab(keys=keys, documents=DOCUMENTS, changelog=tmp_path / "CHANGELOG.md")


def test_keys_are_frozen_once_and_then_verify(lab: Lab) -> None:
    write_key(lab.keys, _key())
    assert verify(lab) == []
    assert verify(lab, all_frozen=True) == ["ALPHA/GEN-1.json: not frozen"]
    assert freeze(lab) == ["ALPHA/GEN-1.json"]
    assert freeze(lab) == []
    assert list(read_freeze(lab.keys / FREEZE_FILE_NAME)) == ["ALPHA/GEN-1.json"]
    assert verify(lab, all_frozen=True) == []


def test_changing_a_frozen_key_fails_the_check(lab: Lab) -> None:
    write_key(lab.keys, _key())
    freeze(lab)
    path = key_path(lab.keys, "ALPHA", "GEN-1")
    path.write_text(path.read_text(encoding="utf-8").replace("Test key.", "Edited."), "utf-8")
    assert verify(lab) == [
        "ALPHA/GEN-1.json: changed after it was frozen; use 'correct' with a reason"
    ]
    said: list[str] = []
    assert main(["freeze"], say=said.append, lab=lab) == 1
    assert said[-1].startswith("error: ALPHA/GEN-1.json changed after it was frozen")
    assert main(["verify"], say=said.append, lab=lab) == 1


def test_a_deleted_frozen_key_fails_the_check(lab: Lab) -> None:
    write_key(lab.keys, _key())
    freeze(lab)
    key_path(lab.keys, "ALPHA", "GEN-1").unlink()
    assert verify(lab) == ["ALPHA/GEN-1.json: frozen but missing"]


def test_a_correction_is_refrozen_and_recorded(lab: Lab) -> None:
    write_key(lab.keys, _key())
    freeze(lab)
    path = key_path(lab.keys, "ALPHA", "GEN-1")
    with pytest.raises(ValueError, match="has not changed"):
        correct(lab, "ALPHA/GEN-1", "nothing to fix")
    path.write_text(path.read_text(encoding="utf-8").replace("Test key.", "Fixed."), "utf-8")
    with pytest.raises(ValueError, match="needs a reason"):
        correct(lab, "ALPHA/GEN-1", " ")
    digest = correct(lab, "ALPHA/GEN-1", "The window rule applies, not R10.", date(2026, 12, 5))
    assert read_freeze(lab.keys / FREEZE_FILE_NAME)["ALPHA/GEN-1.json"] == digest
    log = lab.changelog.read_text(encoding="utf-8")
    assert "## 2026-12-05 · ALPHA/GEN-1" in log
    assert "Reason: The window rule applies, not R10." in log
    assert verify(lab, all_frozen=True) == []
    with pytest.raises(ValueError, match="not frozen"):
        correct(lab, "ALPHA/SWGR-A", "never frozen")


def test_held_out_keys_need_an_independent_author(lab: Lab) -> None:
    write_key(lab.keys, _key("ZETA", "SWGR-Z113", author="author-a"))
    problems = verify(lab)
    assert len(problems) == 1
    assert "held_out keys must come from someone who does not write rules code" in problems[0]
    with pytest.raises(ValueError, match="does not write rules code"):
        freeze(lab)
    write_key(lab.keys, _key("ZETA", "SWGR-Z113", author="author-k"))
    assert verify(lab) == []


def test_keys_citing_changed_or_missing_documents_are_stale(lab: Lab) -> None:
    key = _key()
    first = key.documents[0]
    changed = DocumentRef(path=first.path, sha256="0" * 64)
    gone = DocumentRef(path="ALPHA/GEN-1/removed.pdf", sha256="0" * 64)
    stale = key.model_copy(update={"documents": [changed, gone, *key.documents[1:]]})
    write_key(lab.keys, stale)
    assert verify(lab) == [
        f"ALPHA/GEN-1.json: {first.path} changed after the key was written",
        "ALPHA/GEN-1.json: cites ALPHA/GEN-1/removed.pdf, which no longer exists",
    ]


def test_misplaced_and_invalid_keys_are_reported(lab: Lab) -> None:
    misplaced = lab.keys / "ALPHA" / "SWGR-A.json"
    misplaced.parent.mkdir(parents=True)
    misplaced.write_text(dump_key(_key()), encoding="utf-8")
    (lab.keys / "ALPHA" / "UPS-1.json").write_text("{}", encoding="utf-8")
    assert verify(lab) == [
        "ALPHA/SWGR-A.json: a key for ALPHA/GEN-1 belongs at ALPHA/GEN-1.json",
        "ALPHA/UPS-1.json: not a valid answer key (ValidationError)",
    ]


def test_projects_outside_every_split_are_reported(lab: Lab, tmp_path: Path) -> None:
    splits = tmp_path / "splits.yaml"
    splits.write_text(
        "schema: releasegate-splits/1\nsynthetic: true\nrules_authors: [author-a]\n"
        "splits:\n  - name: held_out\n    purpose: x\n    projects: [ZETA]\n"
        "    independent_authors: true\n",
        encoding="utf-8",
    )
    narrow = Lab(keys=lab.keys, documents=DOCUMENTS, splits_file=splits)
    write_key(lab.keys, _key())
    assert verify(narrow) == ["ALPHA/GEN-1: project ALPHA is in no split"]


def test_the_committed_keys_are_frozen_and_valid() -> None:
    assert verify(Lab(), all_frozen=True) == []
