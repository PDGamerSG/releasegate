"""Write an answer key for one case while looking only at its documents.

The author sees what a user would upload: the files that the set's ``manifest.json``
lists for the package and for the project, with their hashes. The command never opens the
generator's scenario files or label files, so an author cannot copy an answer from them;
it reads nothing outside the manifest. Emails can be printed inline; PDFs, spreadsheets,
XML and photos are listed by path to open in a viewer.

Usage::

    uv run python -m eval.author --documents data/synthetic --project ALPHA --tag SWGR-A \\
        --author author-b

Every field the command line does not give is asked for. With ``--no-input`` a missing or
invalid field is an error instead, which suits scripts and tests.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from datetime import date
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from eval.keys import AnswerKey, DocumentRef, key_path, write_key
from releasegate_core.enums import DecisionStatus, Role, RuleId

DESCRIPTION = "Write an answer key for one case while looking only at its documents."
MANIFEST = "manifest.json"
PROJECT_FOLDER = "project"
FORBIDDEN_FOLDERS = frozenset({"labels", "scenarios", "answer_keys"})

Ask = Callable[[str], str]
Say = Callable[[str], None]


class AuthoringError(ValueError):
    """The case cannot be authored as asked."""


class ManifestFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Annotated[str, Field(min_length=1)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    bytes: Annotated[int, Field(ge=0)]


class Manifest(BaseModel):
    """The documents folder's manifest: file names and hashes, nothing about content."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_: Literal["releasegate-manifest/1"] = Field(alias="schema")
    generator: str
    synthetic: Literal[True]
    project: str
    as_of: date
    files: list[ManifestFile]


def load_manifest(documents_root: Path, project: str) -> Manifest:
    parts = {part.lower() for part in documents_root.resolve().parts}
    if parts & FORBIDDEN_FOLDERS:
        raise AuthoringError(f"{documents_root} is not a documents folder")
    path = documents_root / project / MANIFEST
    if not path.is_file():
        raise AuthoringError(f"no manifest for project {project} under {documents_root}")
    manifest = Manifest.model_validate(json.loads(path.read_text(encoding="utf-8")))
    if manifest.project != project:
        raise AuthoringError(f"{path} is the manifest of {manifest.project}")
    return manifest


def case_files(manifest: Manifest, tag: str) -> list[ManifestFile]:
    """The package's own files, then the project-wide files, as the manifest lists them."""
    own = [f for f in manifest.files if f.path.startswith(f"{tag}/")]
    if not own:
        raise AuthoringError(f"project {manifest.project} has no package {tag}")
    shared = [f for f in manifest.files if f.path.startswith(f"{PROJECT_FOLDER}/")]
    return [*own, *shared]


def describe(documents_root: Path, manifest: Manifest, files: Sequence[ManifestFile]) -> str:
    lines = [f"Documents for this case (as of {manifest.as_of.isoformat()}):"]
    for number, entry in enumerate(files, start=1):
        location = documents_root / manifest.project / entry.path
        lines.append(f"  {number:>2}. {location}  ({entry.bytes:,} bytes, {entry.sha256[:12]})")
    return "\n".join(lines)


def email_text(data: bytes) -> str:
    message = BytesParser(policy=policy.default).parsebytes(data)
    header = "\n".join(
        f"{name}: {message[name]}"
        for name in ("From", "To", "Cc", "Date", "Subject")
        if message[name]
    )
    body = message.get_body(preferencelist=("plain",))
    text = body.get_content() if body is not None else ""
    return f"{header}\n\n{str(text).strip()}"


def _choice[T](text: str, kind: Callable[[str], T]) -> T:
    try:
        return kind(text.strip())
    except ValueError as error:
        raise AuthoringError(f"{text!r} is not valid: {error}") from None


def _rules(text: str) -> list[RuleId]:
    return [_choice(part, RuleId) for part in text.replace(",", " ").split()]


class _Fields:
    """Collects the key's fields from the command line or by asking."""

    def __init__(self, args: argparse.Namespace, ask: Ask | None, say: Say) -> None:
        self.args = args
        self.ask = ask
        self.say = say

    def get[T](self, name: str, prompt: str, parse: Callable[[str], T], given: str | None) -> T:
        if given is not None:
            return parse(given)
        if self.ask is None:
            raise AuthoringError(f"--{name.replace('_', '-')} is required with --no-input")
        while True:
            try:
                return parse(self.ask(prompt))
            except AuthoringError as error:
                self.say(str(error))


def _optional_role(text: str) -> Role | None:
    return None if not text.strip() else _choice(text, Role)


def _optional_date(text: str) -> date | None:
    return None if not text.strip() else _choice(text, date.fromisoformat)


def _text(text: str) -> str:
    if not text.strip():
        raise AuthoringError("a rationale is required")
    return text.strip()


def build_key(
    args: argparse.Namespace,
    manifest: Manifest,
    files: Sequence[ManifestFile],
    ask: Ask | None,
    say: Say,
) -> AnswerKey:
    fields = _Fields(args, ask, say)
    statuses = ", ".join(s.value for s in DecisionStatus)
    status = fields.get(
        "status",
        f"Expected status ({statuses}): ",
        lambda t: _choice(t, DecisionStatus),
        args.status,
    )
    failing = fields.get(
        "failing", "Failing rules (for example R5 R6, or blank): ", _rules, args.failing
    )
    unresolved = fields.get("unresolved", "Unresolved rules (or blank): ", _rules, args.unresolved)
    role = fields.get("role", "Hand-off role (blank for none): ", _optional_role, args.role)
    earliest = fields.get(
        "earliest",
        "Earliest acceptable latest-release date (YYYY-MM-DD, or blank): ",
        _optional_date,
        args.earliest,
    )
    latest = earliest
    if earliest is not None:
        latest = fields.get(
            "latest",
            "Latest acceptable latest-release date (YYYY-MM-DD): ",
            lambda t: _choice(t, date.fromisoformat),
            args.latest,
        )
    rationale = fields.get("rationale", "Rationale (one paragraph): ", _text, args.rationale)
    window = None if earliest is None else {"earliest": earliest, "latest": latest}
    try:
        return AnswerKey.model_validate(
            {
                "project": manifest.project,
                "package_tag": args.tag,
                "as_of": manifest.as_of,
                "expected_status": status,
                "failing_rules": failing,
                "unresolved_rules": unresolved,
                "handoff_role": role,
                "release_date_range": window,
                "rationale": rationale,
                "author": args.author,
                "written_on": args.written_on or date.today(),
                "documents": [
                    DocumentRef(path=f"{manifest.project}/{f.path}", sha256=f.sha256) for f in files
                ],
            }
        )
    except ValidationError as error:
        raise AuthoringError(str(error)) from None


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="python -m eval.author", description=DESCRIPTION)
    cli.add_argument("--documents", type=Path, required=True, help="documents root")
    cli.add_argument("--project", required=True)
    cli.add_argument("--tag", required=True, help="package tag, the case folder")
    cli.add_argument("--author", required=True, help="author id, for example author-b")
    cli.add_argument("--keys", type=Path, default=Path("data") / "answer_keys", help="keys root")
    cli.add_argument("--status")
    cli.add_argument("--failing", help="space-separated rule ids")
    cli.add_argument("--unresolved", help="space-separated rule ids")
    cli.add_argument("--role", help="hand-off role")
    cli.add_argument("--earliest", help="earliest acceptable latest-release date")
    cli.add_argument("--latest", help="latest acceptable latest-release date")
    cli.add_argument("--rationale")
    cli.add_argument("--written-on", type=date.fromisoformat, dest="written_on")
    cli.add_argument("--print-emails", action="store_true", help="print each email inline")
    cli.add_argument("--replace", action="store_true", help="overwrite an existing key")
    cli.add_argument("--no-input", action="store_true", help="never prompt")
    return cli


def main(argv: Sequence[str] | None = None, ask: Ask = input, say: Say = print) -> int:
    args = parser().parse_args(argv)
    try:
        manifest = load_manifest(args.documents, args.project)
        files = case_files(manifest, args.tag)
        target = key_path(args.keys, args.project, args.tag)
        if target.exists() and not args.replace:
            raise AuthoringError(f"{target} exists; pass --replace to write it again")
        say(describe(args.documents, manifest, files))
        if args.print_emails:
            for entry in files:
                if entry.path.endswith(".eml"):
                    data = (args.documents / manifest.project / entry.path).read_bytes()
                    say(f"\n--- {entry.path} ---\n{email_text(data)}")
        key = build_key(args, manifest, files, None if args.no_input else ask, say)
    except AuthoringError as error:
        say(f"error: {error}")
        return 2
    path = write_key(args.keys, key)
    say(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
