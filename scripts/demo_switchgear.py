"""Judge demo: switchgear SWGR-A of synthetic Project Alpha through the MCP server.

Starts the ReleaseGate MCP server over stdio, exactly as Claude Desktop or Amber would,
and calls ``assess_package`` once per variant of the package's files:

1. approved: the purchase order revisions up to Rev 2 match submittal Rev B, approved
   at 3200 A, so the package should be ready;
2. changed: purchase order Rev 3 raises the main bus, breaker frame and trip to 4000 A
   after that approval, so the package should be blocked on R5, citing both pages,
   with the engineer of record to act and a resubmittal request drafted;
3. unreviewed: the reviewed submittals and review transmittals are left out, so no
   approval is on file and the package should go to a person.

The scanned copy of submittal Rev B is left out of every variant: the native Rev B is
sent, and OCR timing on a busy machine is not what this demo shows. Every other file is
sent as it is on disk; the script never edits a result. It prints what
the engine returned and exits 1 when a decision differs from the one above.

    uv run python scripts/demo_switchgear.py            # or: just demo
    uv run python scripts/demo_switchgear.py --json out.json
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import sys
import time
from pathlib import Path
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
AS_OF = "2026-12-07T03:30:00Z"

VARIANTS: list[tuple[str, str, tuple[str, ...], str]] = [
    ("approved", "PO Rev 0 to Rev 2 match the approved 3200 A submittal", ("rev3",), "ready"),
    ("changed", "PO Rev 3 raises the rating to 4000 A after approval", (), "blocked"),
    (
        "unreviewed",
        "The reviewed submittals and review transmittals are removed",
        ("rev3", "reviewed", "RT-SWGR"),
        "needs_human",
    ),
]


SCANNED_COPY = "_scanned"
"""The scanned duplicate of submittal Rev B, left out of every variant."""


def _files(leave_out: tuple[str, ...]) -> list[dict[str, str]]:
    paths = sorted((ALPHA / "project").iterdir()) + sorted((ALPHA / "SWGR-A").iterdir())
    return [
        {"file_name": p.name, "content_base64": base64.b64encode(p.read_bytes()).decode()}
        for p in paths
        if not any(part in p.name for part in (*leave_out, SCANNED_COPY))
    ]


def _cite(evidence: dict[str, Any], names: dict[str, str]) -> str:
    where = names.get(evidence.get("doc_id") or "", evidence.get("doc_id") or "?")
    if evidence.get("page"):
        where += f" p.{evidence['page']}"
    elif evidence.get("row"):
        where += f" row {evidence['row']}"
    return f'{where}: "{evidence["quote"]}"'


def _report(name: str, story: str, expected: str, out: dict[str, Any]) -> list[str]:
    names = {f["doc_id"]: f["file_name"] for f in out["files"]}
    readiness = out["readiness"]
    lines = [
        f"[{name}] {story}",
        f"  files sent: {len(out['files'])}  decision: {out['decision'].upper()}"
        f"  (expected {expected})  time: {out['timing_ms']} ms"
        f"  model cost: ${out['model_cost_usd']:.4f}",
        f"  {readiness['summary']}",
    ]
    for finding in readiness["findings"]:
        if finding["status"] == "pass":
            continue
        lines.append(f"  {finding['rule']} {finding['status']}: {finding['detail']}")
        for evidence in finding["evidence"][:3]:
            lines.append(f"      cites {_cite(evidence, names)}")
    for handoff in readiness["handoffs"][:3]:
        lines.append(f"  hand-off to {handoff['role']}: {handoff['evidence_needed']}")
    window = out.get("window")
    if window and window["status"] == "ok" and window["result"].get("latest_release"):
        result = window["result"]
        lines.append(
            f"  release window: latest {result['latest_release']}, "
            f"slack {result.get('slack_days')} days"
        )
    elif window:
        lines.append(f"  release window: {window['summary']}")
    drafts = (out.get("drafts") or {}).get("result", {}).get("drafts", [])
    if drafts:
        kinds = ", ".join(f"{d['kind']} to {d['to_role']}" for d in drafts)
        lines.append(f"  drafted (not sent): {kinds}")
    return lines


async def _run(json_path: Path | None) -> int:
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "releasegate_mcp"], cwd=str(ROOT)
    )
    failures = 0
    dump: dict[str, Any] = {}
    started = time.perf_counter()
    async with Client(server, read_timeout_seconds=300) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        print(f"MCP server over stdio: {len(tools)} tools; calling assess_package\n")
        for name, story, leave_out, expected in VARIANTS:
            result = await client.call_tool(
                "assess_package",
                {
                    "project_id": "ALPHA",
                    "package_id": "SWGR-A",
                    "as_of": AS_OF,
                    "files": _files(leave_out),
                    "synthetic_data": True,
                },
            )
            if result.is_error or result.structured_content is None:
                print(f"[{name}] tool error: {result.content}")
                failures += 1
                continue
            out = result.structured_content
            dump[name] = out
            print("\n".join(_report(name, story, expected, out)) + "\n")
            if out["decision"] != expected:
                failures += 1
    total = time.perf_counter() - started
    print(f"SYNTHETIC DATA. {len(VARIANTS) - failures}/{len(VARIANTS)} decisions as expected,")
    print(f"{total:.1f} s in all including server start.")
    if json_path is not None:
        json_path.write_text(json.dumps(dump, indent=2, default=str), encoding="utf-8")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, help="also write every result to this file")
    args = parser.parse_args(argv)
    return asyncio.run(_run(args.json))


if __name__ == "__main__":
    raise SystemExit(main())
