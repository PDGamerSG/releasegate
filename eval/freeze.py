"""Freeze answer keys before a run, and fail when a frozen key changes.

The freeze file, ``data/answer_keys/FROZEN.sha256``, lists one ``<sha256>  <path>`` line
per frozen key, in the format ``shasum -a 256 -c`` reads. Commands::

    uv run python -m eval.freeze verify            # every check below; exit 1 on a problem
    uv run python -m eval.freeze freeze            # add keys that are not frozen yet
    uv run python -m eval.freeze correct ALPHA/SWGR-A --reason "..."

``verify`` checks that every frozen key is unchanged and still valid, that every key sits in
a split and that held-out keys come from an independent author, that every document a key
cites still has the hash the author saw, and, with ``--all-frozen``, that no key is
unfrozen. Freezing never rewrites an existing line. A wrong frozen key is fixed only with
``correct``, which records the old and new hash and the reason in ``eval/CHANGELOG.md``
(AGENTS.md §3).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from eval.keys import AnswerKey, key_files, load_key
from eval.splits import SPLITS_FILE, SplitManifest, load_splits

REPO = Path(__file__).resolve().parent.parent
KEYS_ROOT = REPO / "data" / "answer_keys"
DOCUMENTS_ROOT = REPO / "data" / "synthetic"
CHANGELOG = REPO / "eval" / "CHANGELOG.md"
FREEZE_FILE_NAME = "FROZEN.sha256"

Say = Callable[[str], None]


class FreezeError(ValueError):
    """A freeze or correction that would hide a change to a frozen key."""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_freeze(path: Path) -> dict[str, str]:
    """Frozen key paths, relative to the keys root, mapped to their hashes."""
    if not path.exists():
        return {}
    frozen: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        digest, _, name = line.partition("  ")
        if len(digest) != 64 or not name:
            raise FreezeError(f"{path}:{number} is not a '<sha256>  <path>' line")
        if name in frozen:
            raise FreezeError(f"{path}:{number} freezes {name} twice")
        frozen[name] = digest
    return frozen


def write_freeze(path: Path, frozen: dict[str, str]) -> None:
    lines = [f"{digest}  {name}\n" for name, digest in sorted(frozen.items())]
    path.write_text("".join(lines), encoding="utf-8")


@dataclass(frozen=True)
class Lab:
    """Where the keys, the freeze file, the splits and the documents are."""

    keys: Path = KEYS_ROOT
    documents: Path | None = DOCUMENTS_ROOT
    splits_file: Path = SPLITS_FILE
    changelog: Path = CHANGELOG

    @property
    def freeze_file(self) -> Path:
        return self.keys / FREEZE_FILE_NAME

    def relative(self, path: Path) -> str:
        return path.relative_to(self.keys).as_posix()

    def splits(self) -> SplitManifest:
        return load_splits(self.splits_file)


def _document_hashes(documents: Path, project: str) -> dict[str, str]:
    manifest = documents / project / "manifest.json"
    if not manifest.exists():
        return {}
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files: list[dict[str, str]] = data["files"]
    return {f"{project}/{f['path']}": f["sha256"] for f in files}


def _key_problems(
    lab: Lab, path: Path, splits: SplitManifest
) -> tuple[AnswerKey | None, list[str]]:
    name = lab.relative(path)
    try:
        key = load_key(path)
    except (ValidationError, ValueError) as error:
        return None, [f"{name}: not a valid answer key ({error.__class__.__name__})"]
    problems = list(splits.problems(key))
    expected = f"{key.project}/{key.package_tag}.json"
    if name != expected:
        problems.append(f"{name}: a key for {key.case_id} belongs at {expected}")
    if lab.documents is not None:
        hashes = _document_hashes(lab.documents, key.project)
        for document in key.documents:
            current = hashes.get(document.path)
            if current is None:
                problems.append(f"{name}: cites {document.path}, which no longer exists")
            elif current != document.sha256:
                problems.append(f"{name}: {document.path} changed after the key was written")
    return key, problems


def verify(lab: Lab, all_frozen: bool = False) -> list[str]:
    """Every reason the keys may not be used for a run; empty when they may."""
    splits = lab.splits()
    frozen = read_freeze(lab.freeze_file)
    problems: list[str] = []
    for name, digest in sorted(frozen.items()):
        path = lab.keys / name
        if not path.exists():
            problems.append(f"{name}: frozen but missing")
        elif file_sha256(path) != digest:
            problems.append(f"{name}: changed after it was frozen; use 'correct' with a reason")
    for path in key_files(lab.keys):
        _, found = _key_problems(lab, path, splits)
        problems.extend(found)
        if all_frozen and lab.relative(path) not in frozen:
            problems.append(f"{lab.relative(path)}: not frozen")
    return problems


def freeze(lab: Lab) -> list[str]:
    """Freeze every valid key that is not frozen yet. Returns the newly frozen paths."""
    splits = lab.splits()
    frozen = read_freeze(lab.freeze_file)
    for name, digest in frozen.items():
        path = lab.keys / name
        if path.exists() and file_sha256(path) != digest:
            raise FreezeError(f"{name} changed after it was frozen; use 'correct' with a reason")
    added: list[str] = []
    for path in key_files(lab.keys):
        name = lab.relative(path)
        if name in frozen:
            continue
        _, problems = _key_problems(lab, path, splits)
        if problems:
            raise FreezeError("; ".join(problems))
        frozen[name] = file_sha256(path)
        added.append(name)
    write_freeze(lab.freeze_file, frozen)
    return added


def correct(lab: Lab, case_id: str, reason: str, today: date | None = None) -> str:
    """Re-freeze one corrected key and record why in the changelog."""
    if not reason.strip():
        raise FreezeError("a correction needs a reason")
    name = f"{case_id}.json"
    frozen = read_freeze(lab.freeze_file)
    if name not in frozen:
        raise FreezeError(f"{case_id} is not frozen; freeze it instead")
    path = lab.keys / name
    _, problems = _key_problems(lab, path, lab.splits())
    if problems:
        raise FreezeError("; ".join(problems))
    old, new = frozen[name], file_sha256(path)
    if old == new:
        raise FreezeError(f"{case_id} has not changed since it was frozen")
    frozen[name] = new
    write_freeze(lab.freeze_file, frozen)
    when = (today or date.today()).isoformat()
    entry = (
        f"\n## {when} · {case_id}\n\n"
        f"- Frozen hash `{old}` replaced by `{new}`.\n"
        f"- Reason: {reason.strip()}\n"
    )
    if not lab.changelog.exists():
        lab.changelog.write_text(
            "# Answer-key corrections\n\nEvery change to a frozen answer key, with its reason.\n",
            encoding="utf-8",
        )
    with lab.changelog.open("a", encoding="utf-8") as changelog:
        changelog.write(entry)
    return new


def main(argv: Sequence[str] | None = None, say: Say = print, lab: Lab | None = None) -> int:
    cli = argparse.ArgumentParser(prog="python -m eval.freeze", description="Freeze answer keys.")
    commands = cli.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify", help="check the keys and the freeze file")
    check.add_argument("--all-frozen", action="store_true", help="fail on unfrozen keys too")
    commands.add_parser("freeze", help="freeze keys that are not frozen yet")
    fix = commands.add_parser("correct", help="re-freeze one corrected key")
    fix.add_argument("case", help="PROJECT/TAG")
    fix.add_argument("--reason", required=True)
    args = cli.parse_args(argv)
    lab = lab or Lab()
    try:
        if args.command == "verify":
            problems = verify(lab, all_frozen=args.all_frozen)
            for problem in problems:
                say(problem)
            say(f"{len(key_files(lab.keys))} keys, {len(problems)} problems")
            return 1 if problems else 0
        if args.command == "freeze":
            added = freeze(lab)
            say(f"froze {len(added)} keys" + "".join(f"\n  {name}" for name in added))
            return 0
        digest = correct(lab, args.case, args.reason)
        say(f"re-froze {args.case} at {digest}")
        return 0
    except FreezeError as error:
        say(f"error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
