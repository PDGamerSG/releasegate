"""Export the OpenAPI document: ``python -m releasegate_api.openapi [--check]``.

The committed ``apps/api/openapi.json`` is what clients and the web app build against. A
test regenerates it and fails when it differs, so a route change cannot land without its
document. ``--check`` does the same from the command line.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from releasegate_api.app import create_app
from releasegate_api.settings import ApiSettings

DOCUMENT = Path(__file__).resolve().parents[2] / "openapi.json"


def openapi_document() -> dict[str, Any]:
    """The document of an app built with default settings; no database is contacted."""
    with tempfile.TemporaryDirectory() as scratch:
        settings = ApiSettings(
            database_url=f"sqlite:///{Path(scratch) / 'openapi.sqlite3'}",
            storage_backend="local",
            storage_dir=Path(scratch) / "objects",
        )
        return create_app(settings).openapi()


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m releasegate_api.openapi")
    parser.add_argument("--check", action="store_true", help="fail if the file is stale")
    parser.add_argument("--out", type=Path, default=DOCUMENT)
    args = parser.parse_args(argv)
    text = render(openapi_document())
    out: Path = args.out
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{out} is stale; run python -m releasegate_api.openapi", file=sys.stderr)
            return 1
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
