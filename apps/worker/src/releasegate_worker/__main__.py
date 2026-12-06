"""The batch engine run from the command line.

``run`` writes every envelope of every package of one project folder as JSON::

    uv run python -m releasegate_worker run data/synthetic/ALPHA --as-of 2026-12-07

``web-export`` writes the web app's snapshot of the same run and renders the cited pages
for its evidence viewer (``just engine-export``)::

    uv run python -m releasegate_worker web-export data/synthetic/ALPHA \\
        --as-of 2026-12-07T09:00:00+05:30 --out apps/web/src/preview/engine/alpha.json \\
        --image-dir apps/web/public/evidence

``web-export`` writes the document index next to ``--out``, as ``<name>-documents.json``,
so pages that show a document need not load every envelope. Without ``--out`` the JSON
goes to standard output. A line per package goes to standard
error with its decision and how long it took.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from releasegate_docai.ingest import as_of_moment
from releasegate_worker.batch import run_project
from releasegate_worker.web_export import web_snapshot


def _as_of(text: str) -> datetime:
    if "T" in text:
        return as_of_moment(datetime.fromisoformat(text))
    return as_of_moment(datetime.fromisoformat(text).date())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="releasegate_worker")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="run the engine over one project folder")
    web = commands.add_parser("web-export", help="the web app's snapshot of one run")
    web.add_argument("--image-dir", type=Path, required=True, help="where pages render")
    web.add_argument("--url-prefix", default="/evidence", help="the image folder's URL")
    for command in (run, web):
        command.add_argument("project_dir", type=Path, help="e.g. data/synthetic/ALPHA")
        command.add_argument(
            "--as-of",
            required=True,
            type=_as_of,
            help="an ISO date, or a date and time with its offset",
        )
        command.add_argument("--policies-dir", type=Path, default=Path("policies"))
        command.add_argument("--package", action="append", help="only this package")
        command.add_argument("--out", type=Path, help="write the JSON here, not to stdout")
    args = parser.parse_args(argv)

    result = run_project(
        args.project_dir, args.as_of, policies_dir=args.policies_dir, packages=args.package
    )
    for package in result.packages:
        print(
            f"{result.project_id} {package.package_id}: {package.readiness.status.value} "
            f"({package.seconds:.1f}s)",
            file=sys.stderr,
        )
    if args.command == "web-export":
        snapshot = web_snapshot(
            result, args.project_dir, args.image_dir, url_prefix=args.url_prefix
        )
        documents = snapshot.pop("documents")
        if args.out is not None:
            index = {"synthetic_data": snapshot["synthetic_data"], "documents": documents}
            _write(args.out.with_name(f"{args.out.stem}-documents.json"), _json(index))
        else:
            snapshot["documents"] = documents
        text = _json(snapshot)
    else:
        text = result.model_dump_json(indent=2, by_alias=True) + "\n"
    if args.out is None:
        sys.stdout.write(text)
    else:
        _write(args.out, text)
    return 0


def _json(value: object) -> str:
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
