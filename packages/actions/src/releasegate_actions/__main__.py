"""Draft from a file of envelopes: ``python -m releasegate_actions IN.json --out OUT.json``.

The input holds one entry per package, each with its envelopes::

    {"packages": [{"project_id": "ALPHA", "package_id": "SWGR-A", "envelopes": [...]}]}

The output holds one ``draft_actions`` envelope per package, in the same order. The web
app's draft review page reads such a file as its offline snapshot (``just
drafts-export``). Reading and writing local files is all this command does.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from releasegate_actions.engine import DraftInputError, draft_actions
from releasegate_core.drafts import DraftRequest
from releasegate_core.envelope import Envelope


class PackageEnvelopes(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    project_id: str
    package_id: str
    envelopes: list[Envelope] = Field(min_length=1)


class EnvelopeFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    packages: list[PackageEnvelopes] = Field(min_length=1)


def draft_file(source: dict[str, Any]) -> dict[str, Any]:
    """Draft every package of an envelope file; returns the output document."""
    parsed = EnvelopeFile.model_validate(source)
    packages: list[dict[str, Any]] = []
    for package in parsed.packages:
        envelope = draft_actions(DraftRequest(envelopes=package.envelopes))
        if (envelope.project_id, envelope.package_id) != (package.project_id, package.package_id):
            raise DraftInputError(
                f"entry {package.project_id}/{package.package_id} holds envelopes for "
                f"{envelope.project_id}/{envelope.package_id}"
            )
        packages.append(
            {
                "project_id": package.project_id,
                "package_id": package.package_id,
                "drafts": envelope.model_dump(mode="json"),
            }
        )
    return {
        "note": "Drafts written by draft_actions (packages/actions). Never sent.",
        "synthetic_data": any(p["drafts"]["synthetic_data"] for p in packages),
        "packages": packages,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m releasegate_actions", description=__doc__)
    parser.add_argument("source", type=Path, help="JSON file of envelopes per package")
    parser.add_argument("--out", type=Path, help="where to write the drafts (default: stdout)")
    args = parser.parse_args(argv)
    try:
        document = draft_file(json.loads(args.source.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValidationError, DraftInputError) as error:
        print(f"cannot draft from {args.source}: {error}", file=sys.stderr)
        return 1
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
