"""Write the weekly brief and the release evidence packets from a file of envelopes.

``python -m releasegate_actions.views_export IN.json --brief OUT.json --evidence-dir DIR``

The input has the same shape ``python -m releasegate_actions`` reads: one entry per
package, each with its envelopes. The brief covers every package. Each package with a
readiness verdict gets a printable evidence packet, ``DIR/<PROJECT>-<PACKAGE>.html``,
listed in ``DIR/index.json`` with its verdict digest. The web app serves both as its
offline snapshot (``just views-export``). Reading and writing local files is all this
command does.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from releasegate_actions.__main__ import EnvelopeFile, PackageEnvelopes
from releasegate_actions.executive_brief import BriefInputError, brief_text, executive_brief
from releasegate_actions.release_evidence import (
    PacketInputError,
    printable_packet,
    release_evidence_packet,
)
from releasegate_core.enums import ToolName
from releasegate_core.envelope import Envelope
from releasegate_core.executive_brief import ExecutiveBrief, ExecutiveBriefRequest
from releasegate_core.release_evidence import ReleaseEvidencePacket, ReleaseEvidenceRequest


class BriefSnapshot(BaseModel):
    """The weekly brief and its email-ready text, as the web app reads them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    brief: ExecutiveBrief
    text: str


class PacketEntry(BaseModel):
    """One printable packet in the evidence index."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str
    package_id: str
    status: str
    run_id: str
    verdict_sha256: str
    documents: int
    file: str


def _latest(envelopes: list[Envelope], tool: ToolName) -> Envelope | None:
    found = [e for e in envelopes if e.tool == tool]
    return max(found, key=lambda e: e.as_of) if found else None


def package_packet(package: PackageEnvelopes) -> ReleaseEvidencePacket | None:
    """The packet of a package's latest verdict, with its matching controlling records."""
    verdict = _latest(package.envelopes, ToolName.CHECK_RELEASE_READINESS)
    if verdict is None:
        return None
    controlling = next(
        (
            e
            for e in package.envelopes
            if e.tool == ToolName.RESOLVE_CONTROLLING_RECORDS and e.as_of == verdict.as_of
        ),
        None,
    )
    return release_evidence_packet(
        ReleaseEvidenceRequest(verdict=verdict, controlling_records=controlling)
    )


def brief_snapshot(parsed: EnvelopeFile) -> BriefSnapshot:
    envelopes = [
        e
        for package in parsed.packages
        for e in package.envelopes
        if e.tool in (ToolName.CHECK_RELEASE_READINESS, ToolName.COMPUTE_RELEASE_WINDOW)
    ]
    brief = executive_brief(ExecutiveBriefRequest(envelopes=envelopes))
    return BriefSnapshot(brief=brief, text=brief_text(brief))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _dump(model: BaseModel | list[Any]) -> str:
    data = model.model_dump(mode="json") if isinstance(model, BaseModel) else model
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_packets(parsed: EnvelopeFile, directory: Path) -> list[PacketEntry]:
    entries: list[PacketEntry] = []
    for package in parsed.packages:
        packet = package_packet(package)
        if packet is None:
            continue
        name = f"{package.project_id}-{package.package_id}.html"
        _write(directory / name, printable_packet(packet))
        entries.append(
            PacketEntry(
                project_id=package.project_id,
                package_id=package.package_id,
                status=packet.verdict.status.value,
                run_id=packet.verdict.run_id,
                verdict_sha256=packet.verdict_sha256,
                documents=len(packet.documents),
                file=name,
            )
        )
    _write(directory / "index.json", _dump([e.model_dump(mode="json") for e in entries]))
    return entries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m releasegate_actions.views_export", description=__doc__
    )
    parser.add_argument("source", type=Path, help="JSON file of envelopes per package")
    parser.add_argument("--brief", type=Path, help="where to write the weekly brief JSON")
    parser.add_argument("--evidence-dir", type=Path, help="where to write evidence packets")
    args = parser.parse_args(argv)
    try:
        parsed = EnvelopeFile.model_validate(json.loads(args.source.read_text(encoding="utf-8")))
        if args.brief is not None:
            _write(args.brief, _dump(brief_snapshot(parsed)))
        if args.evidence_dir is not None:
            write_packets(parsed, args.evidence_dir)
    except (
        OSError,
        json.JSONDecodeError,
        ValidationError,
        BriefInputError,
        PacketInputError,
    ) as error:
        print(f"cannot export views from {args.source}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
