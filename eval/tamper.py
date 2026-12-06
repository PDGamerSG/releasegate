"""Check corrupted citations from synthetic Project Alpha with the evaluation verifier.

Run with `uv run python -m eval.tamper`. No answer keys are used.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path
from typing import cast

from pydantic import BaseModel

from eval.citations import citation_found, manifest_index
from releasegate_core.evidence import Evidence
from releasegate_docai.ingest import ingest_folder
from releasegate_worker.batch import package_folders

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ROOT / "data" / "synthetic"
REPORT = ROOT / "eval" / "reports" / "tamper.md"

_UNIT = re.compile(r"\d\s*(?P<unit>kAIC|kA|AF|AT|A|kV|V|kVA|kW|Hz|days|weeks)\b")
_OTHER_UNIT = {
    "kAIC": "AIC",
    "kA": "A",
    "AF": "AT",
    "AT": "AF",
    "A": "kA",
    "kV": "V",
    "V": "kV",
    "kVA": "kW",
    "kW": "kVA",
    "Hz": "kHz",
    "days": "weeks",
    "weeks": "days",
}
_IDENTIFIER = re.compile(r"\b(?=[A-Z0-9-]*\d)[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b")
_DIGIT = re.compile(r"[0-9]")


def _citations(value: object) -> Iterator[Evidence]:
    if isinstance(value, Evidence):
        yield value
    elif isinstance(value, BaseModel):
        for _, field in value:
            yield from _citations(field)
    elif isinstance(value, dict):
        for item in cast(dict[object, object], value).values():
            yield from _citations(item)
    elif isinstance(value, (list, tuple)):
        for item in cast(Sequence[object], value):
            yield from _citations(item)


def alpha_citations(folder: Path) -> list[Evidence]:
    """Distinct citations retained by ingestion across all Alpha package snapshots."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(manifest["as_of"])
    citations: dict[Evidence, None] = {}
    for package in package_folders(folder):
        records = ingest_folder(package, "ALPHA", package.name, as_of).records
        citations.update(dict.fromkeys(_citations(records)))
    return list(citations)


def corrupt(quote: str) -> tuple[str, str]:
    """One deterministic replacement, with the original citation location held fixed."""
    unit = _UNIT.search(quote)
    if unit is not None:
        start, end = unit.span("unit")
        return "Unit changed", quote[:start] + _OTHER_UNIT[unit["unit"]] + quote[end:]
    identifier = _IDENTIFIER.search(quote)
    if identifier is not None:
        return "Synthetic model substituted for identifier", (
            quote[: identifier.start()] + "RGX-804X" + quote[identifier.end() :]
        )
    digit = _DIGIT.search(quote)
    if digit is not None:
        replacement = str((int(digit[0]) + 1) % 10)
        return "Digit changed", quote[: digit.start()] + replacement + quote[digit.end() :]
    return "Invented text", quote + " SYNTHETIC-TAMPER-Z91"


def benchmark(citations: Sequence[Evidence], index: dict[str, Path]) -> tuple[str, bool]:
    """Score positives and mutations, listing every failed control or surviving change."""
    totals: Counter[str] = Counter()
    stopped: Counter[str] = Counter()
    originals_found = 0
    exceptions: list[str] = []
    for evidence in citations:
        path = index.get(evidence.sha256 or "")
        coordinates = evidence.model_dump_json(
            include={"page", "bbox", "sheet", "row", "column", "locator"}, exclude_none=True
        )
        location = f"{path.name if path else evidence.doc_id}, {coordinates}"
        baseline = citation_found(evidence, index)
        if baseline is True:
            originals_found += 1
        else:
            exceptions.append(f"- Original {evidence.quote!r} returned {baseline} at {location}.")
        kind, quote = corrupt(evidence.quote)
        totals[kind] += 1
        mutated = evidence.model_copy(update={"quote": quote})
        found = citation_found(mutated, index)
        if found is False:
            stopped[kind] += 1
        else:
            outcome = "passed" if found is True else "could not be checked"
            exceptions.append(f"- Mutation {evidence.quote!r} → {quote!r} {outcome} at {location}.")

    count = len(citations)
    headline = f"{stopped.total()}/{count} tampered values stopped"
    lines = [
        "# Citation tamper benchmark",
        "",
        f"**{headline}.** Original citations verified: {originals_found}/{count}.",
        "",
        "SYNTHETIC DATA. The run ingests all six Project Alpha dev packages and their shared",
        "files. It checks one corruption for each distinct citation retained in the extracted",
        "records. Shared citations count once. Ingestion retains one copy of duplicate",
        "schedule activities and prefers native text to duplicate scanned revisions.",
        "",
        "The verifier checks the changed printed text at its original document and location.",
        "The score measures detection of these changes to the quoted text.",
        "",
        "| Mutation | Stopped | Attempted |",
        "|---|---:|---:|",
        *(f"| {kind} | {stopped[kind]} | {totals[kind]} |" for kind in sorted(totals)),
        "",
        "The model substitution inserts a fictional model identifier. A separate test swaps",
        "two model numbers between pages of a synthetic PDF.",
        "",
    ]
    if exceptions:
        lines.extend(["## Exceptions", "", *exceptions, ""])
    lines.append("Rerun with `uv run python -m eval.tamper`.")
    return "\n".join(lines) + "\n", count > 0 and not exceptions


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=REPORT, help="report output path")
    args = parser.parse_args(argv)
    report, passed = benchmark(alpha_citations(DOCUMENTS / "ALPHA"), manifest_index(DOCUMENTS))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8", newline="\n")
    print(report, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
