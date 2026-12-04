"""Versioned prompts, kept as files and locked by hash.

Prompts are code (BUILD_GUIDE §9). Each one is a Markdown file under
``packages/docai/prompts/`` with YAML front matter::

    ---
    id: classify
    version: 1
    task: classify
    description: Decide which kind of project document a file is.
    effort: low
    max_tokens: 1024
    ---
    You classify construction project documents...

The body is the system prompt. ``prompts.lock`` beside the files records one
``<id> <version> <sha256>`` line per released version, and is never rewritten. Changing a
prompt's file while keeping its version changes its hash, and :func:`check` fails, so CI
fails; the fix is to raise the version and run ``lock``. Every model call names its prompt,
and the id, version and hash go into the call's ``ModelUsage`` record. Commands::

    uv run python -m releasegate_docai.llm.prompts check
    uv run python -m releasegate_docai.llm.prompts lock
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from releasegate_docai.llm.client import Effort, PromptRef, Task

PROMPTS_ROOT = Path(__file__).resolve().parents[3] / "prompts"
"""``packages/docai/prompts``; ``RG_PROMPT_DIR`` overrides it."""
LOCK_NAME = "prompts.lock"
FENCE = "---"

Say = Callable[[str], None]


class PromptError(ValueError):
    """A prompt file that cannot be used, or a change the lock does not allow."""


class PromptMeta(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,47}$")]
    version: Annotated[int, Field(ge=1)]
    task: Task
    description: Annotated[str, Field(min_length=1, max_length=200)]
    effort: Effort | None = None
    max_tokens: Annotated[int, Field(ge=1, le=16000)] | None = None


class Prompt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: PromptMeta
    text: Annotated[str, Field(min_length=1)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    """Hash of the whole file, front matter included."""

    @property
    def id(self) -> str:
        return self.meta.id

    @property
    def version(self) -> int:
        return self.meta.version

    @property
    def ref(self) -> PromptRef:
        return PromptRef(id=self.meta.id, version=str(self.meta.version), hash=self.sha256)


def default_root() -> Path:
    override = os.environ.get("RG_PROMPT_DIR")
    return Path(override) if override else PROMPTS_ROOT


def parse_prompt(data: bytes, name: str = "prompt") -> Prompt:
    text = data.decode("utf-8")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != FENCE:
        raise PromptError(f"{name}: must start with '---' front matter")
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == FENCE), None)
    if end is None:
        raise PromptError(f"{name}: front matter is not closed with '---'")
    try:
        raw: Any = yaml.safe_load("".join(lines[1:end]))
        meta = PromptMeta.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as error:
        raise PromptError(f"{name}: invalid front matter ({type(error).__name__})") from error
    body = "".join(lines[end + 1 :]).strip()
    if not body:
        raise PromptError(f"{name}: has no prompt text")
    return Prompt(meta=meta, text=body, sha256=hashlib.sha256(data).hexdigest())


def load_prompts(root: Path) -> dict[str, Prompt]:
    """Every prompt under ``root``, by id. File names must be ``<id>.md``."""
    prompts: dict[str, Prompt] = {}
    for path in sorted(root.glob("*.md")):
        if path.name == "README.md":
            continue
        prompt = parse_prompt(path.read_bytes(), path.name)
        if path.stem != prompt.id:
            raise PromptError(f"{path.name}: holds prompt {prompt.id}; name it {prompt.id}.md")
        prompts[prompt.id] = prompt
    return prompts


LockKey = tuple[str, int]


def read_lock(path: Path) -> dict[LockKey, str]:
    if not path.exists():
        return {}
    lock: dict[LockKey, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 3 or not parts[1].isdigit() or len(parts[2]) != 64:
            raise PromptError(f"{path.name}:{number} is not an '<id> <version> <sha256>' line")
        key = (parts[0], int(parts[1]))
        if key in lock:
            raise PromptError(f"{path.name}:{number} locks {parts[0]} v{parts[1]} twice")
        lock[key] = parts[2]
    return lock


def write_lock(path: Path, lock: dict[LockKey, str]) -> None:
    header = "# Released prompt versions: <id> <version> <sha256>. Never edit a line.\n"
    lines = [f"{pid} {version} {digest}\n" for (pid, version), digest in sorted(lock.items())]
    path.write_text(header + "".join(lines), encoding="utf-8")


def _problems(prompts: dict[str, Prompt], lock: dict[LockKey, str]) -> list[str]:
    problems: list[str] = []
    for prompt in prompts.values():
        locked = lock.get((prompt.id, prompt.version))
        newest = max((v for pid, v in lock if pid == prompt.id), default=0)
        if locked is not None and locked != prompt.sha256:
            problems.append(
                f"{prompt.id} v{prompt.version} changed after release; raise its version "
                "and run 'lock'"
            )
        elif locked is None and prompt.version <= newest:
            problems.append(f"{prompt.id} v{prompt.version} is not above the released v{newest}")
        elif locked is None:
            problems.append(f"{prompt.id} v{prompt.version} is not locked; run 'lock'")
    return problems


def check(root: Path) -> list[str]:
    """Every reason the prompts may not be used; empty when they may."""
    try:
        return _problems(load_prompts(root), read_lock(root / LOCK_NAME))
    except PromptError as error:
        return [str(error)]


def lock(root: Path) -> list[str]:
    """Lock every new prompt version. Refuses if a released version was edited."""
    prompts = load_prompts(root)
    current = read_lock(root / LOCK_NAME)
    added: list[str] = []
    for prompt in prompts.values():
        key = (prompt.id, prompt.version)
        if key in current:
            continue
        newest = max((v for pid, v in current if pid == prompt.id), default=0)
        if prompt.version <= newest:
            raise PromptError(f"{prompt.id} v{prompt.version} is not above the released v{newest}")
        current[key] = prompt.sha256
        added.append(f"{prompt.id} v{prompt.version}")
    problems = _problems(prompts, current)
    if problems:
        raise PromptError("; ".join(problems))
    write_lock(root / LOCK_NAME, current)
    return added


class PromptRegistry:
    """The checked prompts of one folder. Refuses to load if any prompt is unlocked."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or default_root()
        problems = check(self.root)
        if problems:
            raise PromptError("; ".join(problems))
        self._prompts = load_prompts(self.root)

    def get(self, prompt_id: str) -> Prompt:
        try:
            return self._prompts[prompt_id]
        except KeyError:
            raise PromptError(f"no prompt {prompt_id} under {self.root}") from None

    def ids(self) -> list[str]:
        return sorted(self._prompts)


def main(argv: Sequence[str] | None = None, say: Say = print) -> int:
    cli = argparse.ArgumentParser(
        prog="python -m releasegate_docai.llm.prompts", description="Check or lock prompts."
    )
    cli.add_argument("command", choices=["check", "lock"])
    cli.add_argument("--root", type=Path, default=None)
    args = cli.parse_args(argv)
    root: Path = args.root or default_root()
    if args.command == "check":
        problems = check(root)
        for problem in problems:
            say(problem)
        say(f"{len(problems)} problems")
        return 1 if problems else 0
    try:
        added = lock(root)
    except PromptError as error:
        say(f"error: {error}")
        return 1
    say(f"locked {len(added)} prompt versions" + "".join(f"\n  {a}" for a in added))
    return 0


if __name__ == "__main__":
    sys.exit(main())
