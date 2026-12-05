"""Ingest a package folder from disk, and the command line around it.

A package folder holds the package's documents; its sibling ``project/`` folder holds the
project-wide ones (contract, authority matrix, schedules), which every package reads.
``manifest.json`` files and hidden files are not documents and are skipped. A project
whose ``manifest.json`` says ``"synthetic": true`` gives records marked synthetic.

```bash
uv run python -m releasegate_docai.ingest data/synthetic/ALPHA/SWGR-A \\
  --project ALPHA --package SWGR-A --as-of 2026-12-07
```
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime, time
from pathlib import Path

from releasegate_core.enums import PackageType
from releasegate_docai.ingest.pipeline import (
    IngestedDocuments,
    IngestResult,
    InputFile,
    PackageTypeError,
    ingest_documents,
    ingest_package,
)
from releasegate_docai.ingest.readers import DEFAULT_READERS, ReaderRegistry

PROJECT_FOLDER = "project"
_SKIPPED = frozenset({"manifest.json"})


def as_of_moment(value: date | datetime) -> datetime:
    """An aware ``as_of``. A bare date means noon UTC that day, which falls on the same
    calendar day in every project time zone from UTC-11 to UTC+11."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("as_of needs a time zone")
        return value
    return datetime.combine(value, time(12, 0), tzinfo=UTC)


def _files(folder: Path) -> list[InputFile]:
    return [
        InputFile(name=path.name, data=path.read_bytes())
        for path in sorted(folder.iterdir())
        if path.is_file() and not path.name.startswith(".") and path.name not in _SKIPPED
    ]


def package_folder(path: Path, package_id: str) -> Path:
    """``path`` itself, or its ``package_id`` subfolder when ``path`` is a project folder."""
    inner = path / package_id
    return inner if inner.is_dir() else path


def is_synthetic(package: Path) -> bool:
    manifest = package.parent / "manifest.json"
    if not manifest.is_file():
        return False
    try:
        return json.loads(manifest.read_text("utf-8")).get("synthetic") is True
    except (ValueError, AttributeError):
        return False


def folder_files(path: Path, package_id: str) -> list[InputFile]:
    """The package folder's files, then the project folder's."""
    package = package_folder(path, package_id)
    if not package.is_dir():
        raise FileNotFoundError(f"{package} is not a folder")
    files = _files(package)
    project = package.parent / PROJECT_FOLDER
    if project.is_dir() and project != package:
        files += _files(project)
    return files


def ingest_folder(
    path: Path | str,
    project_id: str,
    package_id: str,
    as_of: date | datetime,
    *,
    package_type: PackageType | None = None,
    readers: ReaderRegistry = DEFAULT_READERS,
) -> IngestResult:
    """Ingest a package folder and its sibling ``project/`` folder."""
    folder = Path(path)
    return ingest_package(
        folder_files(folder, package_id),
        project_id=project_id,
        package_id=package_id,
        as_of=as_of_moment(as_of),
        package_type=package_type,
        readers=readers,
        synthetic_data=is_synthetic(package_folder(folder, package_id)),
    )


def _as_of(text: str) -> date | datetime:
    try:
        return date.fromisoformat(text)
    except ValueError:
        moment = datetime.fromisoformat(text)
        if moment.tzinfo is None:
            raise argparse.ArgumentTypeError("a time needs a zone, e.g. +05:30") from None
        return moment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m releasegate_docai.ingest",
        description="Read a package folder into PackageRecords JSON.",
    )
    parser.add_argument("folder", type=Path, help="the package folder (or its project folder)")
    parser.add_argument("--project", required=True, help="project id, e.g. ALPHA")
    parser.add_argument("--package", required=True, help="package tag, e.g. SWGR-A")
    parser.add_argument(
        "--as-of", required=True, type=_as_of, help="a date, or a date and time with a zone"
    )
    parser.add_argument("--package-type", type=PackageType, choices=list(PackageType), default=None)
    parser.add_argument(
        "--envelope",
        action="store_true",
        help="print the ingest_documents envelope and the full result, not just the records",
    )
    args = parser.parse_args(argv)
    package = package_folder(args.folder, args.package)
    try:
        output: IngestedDocuments | IngestResult
        if args.envelope:
            output = ingest_documents(
                folder_files(args.folder, args.package),
                project_id=args.project,
                package_id=args.package,
                as_of=as_of_moment(args.as_of),
                package_type=args.package_type,
                synthetic_data=is_synthetic(package),
            )
            print(output.model_dump_json(indent=2, by_alias=True))
        else:
            output = ingest_folder(
                args.folder,
                args.project,
                args.package,
                args.as_of,
                package_type=args.package_type,
            )
            print(output.records.model_dump_json(indent=2))
    except (PackageTypeError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


__all__ = [
    "PROJECT_FOLDER",
    "as_of_moment",
    "folder_files",
    "ingest_folder",
    "is_synthetic",
    "main",
    "package_folder",
]
