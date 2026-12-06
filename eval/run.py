"""The evaluation runner (SPEC §18): run the real pipeline on a split and score it.

``uv run python -m eval.run --split dev`` runs the whole engine, exactly as a user's
upload is run (:mod:`releasegate_worker.batch`), over every package of every project in
the split, as of the date the project's manifest states, then scores what it returned:

* against the frozen answer key of each case that has one (:mod:`eval.metrics`):
  decision accuracy, false readies, hand-off rate, release date error and calibration;
* on every case, key or not: whether each document citation's quote is printed where the
  citation says (:mod:`eval.citations`), how many cases were decided without a person,
  the decisions returned, and cost and latency per case.

A case with no key is never counted as right or wrong. The report says how many cases
were scored against a key, so a run with no keys cannot pass for an accuracy figure.

The held-out split is sealed: it runs only with ``--publish``, and its first run is
published as it is, misses included. Never tune prompts, rules or thresholds on it.

The report goes to ``eval/reports/<split>.json``, ``<split>.md`` and ``<split>.html``. The
full envelopes of every case are stored next to it, in ``<split>/<project>/<package>.json``,
and each case in the reports links to its own file.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from eval.citations import citation_found, manifest_index
from eval.keys import AnswerKey, key_path, load_key
from eval.metrics import CaseOutcome, Metrics, percentile, score
from eval.splits import SplitName, load_splits
from releasegate_core.enums import DecisionStatus, EnvelopeStatus
from releasegate_core.envelope import Envelope
from releasegate_core.evidence import Evidence
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import as_of_moment
from releasegate_worker.batch import package_folders, run_package

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ROOT / "data" / "synthetic"
KEYS = ROOT / "data" / "answer_keys"
POLICIES = ROOT / "policies"
REPORTS = Path(__file__).resolve().parent / "reports"

_DECISIONS = {
    EnvelopeStatus.READY: DecisionStatus.READY,
    EnvelopeStatus.READY_PARTIAL: DecisionStatus.READY_PARTIAL,
    EnvelopeStatus.BLOCKED: DecisionStatus.BLOCKED,
    EnvelopeStatus.NEEDS_HUMAN: DecisionStatus.NEEDS_HUMAN,
}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CaseResult(_Model):
    """What the product returned for one package, and its key when there is one."""

    case_id: str
    project: str
    package: str
    as_of: date
    status: DecisionStatus
    expected_status: DecisionStatus | None = None
    """``None`` when the case has no frozen key yet."""
    correct: bool | None = None
    false_ready: bool | None = None
    failing_rules: list[str] = Field(default_factory=list[str])
    unresolved_rules: list[str] = Field(default_factory=list[str])
    handoff_roles: list[str] = Field(default_factory=list[str])
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    latest_release: date | None = None
    citations_checked: int
    citations_found: int
    citations_missed: list[str] = Field(default_factory=list[str])
    """``doc_id: quote`` of each citation whose quote was not found where it points."""
    cost_usd: float
    latency_ms: float
    envelopes: str | None = None
    """Where this case's full envelopes are stored, relative to the report."""


class RunReport(_Model):
    split: str
    projects: list[str]
    run_at: datetime
    synthetic_data: bool
    cases: list[CaseResult]
    keyed_cases: int
    """Cases scored against a frozen answer key."""
    metrics: Metrics | None = None
    """Scores against the keys; ``None`` when no case has a key yet."""
    decisions: dict[str, int]
    decisive_coverage: float | None
    citation_accuracy: float | None
    citations_checked: int
    latency_ms_p50: float | None
    latency_ms_p95: float | None
    cost_usd_total: float


def _evidence(envelopes: Sequence[Envelope | None]) -> list[Evidence]:
    found: list[Evidence] = []
    for envelope in envelopes:
        if envelope is None:
            continue
        for finding in envelope.findings:
            found.extend(finding.evidence)
    return found


def _cost(envelopes: Sequence[Envelope | None]) -> float:
    return float(sum(u.cost_usd or 0 for e in envelopes if e is not None for u in e.model_usage))


def _manifest_as_of(project_dir: Path) -> date:
    manifest = json.loads((project_dir / "manifest.json").read_text(encoding="utf-8"))
    return date.fromisoformat(manifest["as_of"])


def run_case(
    folder: Path,
    project: str,
    as_of: date,
    key: AnswerKey | None,
    index: dict[str, Path],
    envelope_dir: Path | None = None,
) -> tuple[CaseResult, CaseOutcome | None]:
    policy = load_policy(POLICIES / f"{project.lower()}.yaml", relative_to=ROOT)
    started = time.perf_counter()
    run = run_package(folder, project, as_of_moment(as_of), policy)
    latency = (time.perf_counter() - started) * 1000
    envelopes = [run.readiness, run.configuration, run.window]
    checks: list[tuple[Evidence, bool]] = []
    for evidence in _evidence(envelopes):
        found = citation_found(evidence, index)
        if found is not None:
            checks.append((evidence, found))
    decision: dict[str, Any] = (run.readiness.result or {}).get("decision", {})
    status = _DECISIONS[run.readiness.status]
    window = run.window.result if run.window is not None else None
    latest = (window or {}).get("latest_release")
    latest_day = date.fromisoformat(latest) if isinstance(latest, str) else None
    roles = [h.role.value for h in run.readiness.handoffs]
    stored: str | None = None
    if envelope_dir is not None:
        target = envelope_dir / project / f"{folder.name}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        dumped = {
            "synthetic_data": True,
            "case_id": f"{project}/{folder.name}",
            "as_of": as_of.isoformat(),
            "readiness": run.readiness.model_dump(mode="json", by_alias=True),
            "configuration": run.configuration.model_dump(mode="json", by_alias=True),
            "window": (run.window.model_dump(mode="json", by_alias=True) if run.window else None),
            "window_error": run.window_error,
        }
        target.write_text(json.dumps(dumped, indent=1) + "\n", "utf-8")
        stored = f"{envelope_dir.name}/{project}/{folder.name}.json"
    confidence = run.readiness.confidence or 0.0
    outcome = (
        CaseOutcome(
            case_id=key.case_id,
            key=key,
            status=status,
            handoff_roles=[h.role for h in run.readiness.handoffs],
            confidence=confidence,
            latest_release=latest_day,
            citations_found=[found for _, found in checks],
            cost_usd=_cost(envelopes),
            latency_ms=latency,
        )
        if key is not None
        else None
    )
    result = CaseResult(
        case_id=f"{project}/{folder.name}",
        project=project,
        package=folder.name,
        as_of=as_of,
        status=status,
        expected_status=key.expected_status if key is not None else None,
        correct=outcome.correct if outcome is not None else None,
        false_ready=outcome.false_ready if outcome is not None else None,
        failing_rules=list(decision.get("failing", [])),
        unresolved_rules=list(decision.get("unresolved", [])),
        handoff_roles=roles,
        confidence=confidence,
        latest_release=latest_day,
        citations_checked=len(checks),
        citations_found=sum(found for _, found in checks),
        citations_missed=[f"{e.doc_id}: {e.quote}" for e, found in checks if not found],
        cost_usd=_cost(envelopes),
        latency_ms=round(latency, 1),
        envelopes=stored,
    )
    return result, outcome


def run_split(
    split: SplitName,
    *,
    documents: Path = DOCUMENTS,
    keys: Path = KEYS,
    projects: Sequence[str] | None = None,
    packages: Sequence[str] | None = None,
    envelope_dir: Path | None = None,
) -> RunReport:
    """Run every package of the split's projects; store full envelopes in ``envelope_dir``."""
    chosen = list(projects) if projects else load_splits().projects(split)
    index = manifest_index(documents)
    wanted = {p.upper() for p in packages} if packages else None
    results: list[CaseResult] = []
    outcomes: list[CaseOutcome] = []
    for project in chosen:
        project_dir = documents / project
        default_day = _manifest_as_of(project_dir)
        for folder in package_folders(project_dir):
            if wanted is not None and folder.name.upper() not in wanted:
                continue
            path = key_path(keys, project, folder.name)
            key = load_key(path) if path.is_file() else None
            day = key.as_of if key is not None else default_day
            result, outcome = run_case(folder, project, day, key, index, envelope_dir)
            results.append(result)
            if outcome is not None:
                outcomes.append(outcome)
            print(
                f"{result.case_id}: {result.status.value}"
                + (f" (key: {result.expected_status.value})" if result.expected_status else "")
                + f", citations {result.citations_found}/{result.citations_checked}",
                file=sys.stderr,
            )
    checked = sum(r.citations_checked for r in results)
    found = sum(r.citations_found for r in results)
    latencies = [r.latency_ms for r in results]
    return RunReport(
        split=split,
        projects=chosen,
        run_at=datetime.now(UTC),
        synthetic_data=True,
        cases=results,
        keyed_cases=len(outcomes),
        metrics=score(outcomes) if outcomes else None,
        decisions=dict(Counter(r.status.value for r in results)),
        decisive_coverage=(
            sum(r.status is not DecisionStatus.NEEDS_HUMAN for r in results) / len(results)
            if results
            else None
        ),
        citation_accuracy=found / checked if checked else None,
        citations_checked=checked,
        latency_ms_p50=percentile(latencies, 50),
        latency_ms_p95=percentile(latencies, 95),
        cost_usd_total=sum(r.cost_usd for r in results),
    )


def _share(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _days(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}"


def markdown(report: RunReport) -> str:
    """A short human-readable report of one run."""
    lines = [
        f"# Evaluation run: {report.split} split",
        "",
        f"SYNTHETIC. Projects {', '.join(report.projects)}; "
        f"run at {report.run_at:%Y-%m-%d %H:%M} UTC.",
        "",
        f"- Cases: {len(report.cases)}; scored against a frozen answer key: {report.keyed_cases}",
        f"- Decisions: {', '.join(f'{k} {v}' for k, v in sorted(report.decisions.items()))}",
        f"- Decided without a person: {_share(report.decisive_coverage)}",
        f"- Citation accuracy: {_share(report.citation_accuracy)} of "
        f"{report.citations_checked} checked citations",
        f"- Latency per case: p50 {report.latency_ms_p50 or 0:.0f} ms, "
        f"p95 {report.latency_ms_p95 or 0:.0f} ms; model cost USD {report.cost_usd_total:.4f}",
    ]
    m = report.metrics
    if m is None:
        lines += [
            "",
            "No case has a frozen answer key yet, so decision accuracy and false readies are "
            "not scored. Keys are written by someone who did not write the rules "
            "(`eval/README.md`).",
        ]
    else:
        lines += [
            "",
            "## Against the answer keys",
            "",
            f"- Decision accuracy: {_share(m.decision_accuracy)} of {m.cases}",
            f"- False readies: {m.false_ready}"
            + (f" ({', '.join(m.false_ready_cases)})" if m.false_ready_cases else ""),
            f"- Hand-off to the right role: {_share(m.handoff_rate)}",
            f"- Release date error: {_days(m.release_date_error_days)} "
            f"days mean over {m.release_dates_scored} cases",
        ]
    lines += [
        "",
        "## Cases",
        "",
        "| Case | Decision | Key | Failing | Unresolved | Hand-off | Citations |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in report.cases:
        key = c.expected_status.value if c.expected_status else "no key"
        mark = "" if c.correct is None else (" ✓" if c.correct else " ✗")
        lines.append(
            f"| {_case_link(c)} | {c.status.value}{mark} | {key} "
            f"| {', '.join(c.failing_rules) or '-'} "
            f"| {', '.join(c.unresolved_rules) or '-'} | {', '.join(c.handoff_roles) or '-'} "
            f"| {c.citations_found}/{c.citations_checked} |"
        )
    wrong = [c for c in report.cases if c.correct is False]
    if wrong:
        lines += ["", "## Decisions that differ from the key", ""]
        lines += [
            f"- {_case_link(c)}: returned {c.status.value}, key "
            f"{c.expected_status.value if c.expected_status else '-'}"
            for c in wrong
        ]
    missed = [(c, m) for c in report.cases for m in c.citations_missed]
    if missed:
        lines += ["", "## Citations not found where they point", ""]
        lines += [f"- {_case_link(case)}: {miss}" for case, miss in missed]
    return "\n".join(lines) + "\n"


def _case_link(case: CaseResult) -> str:
    return f"[{case.case_id}]({case.envelopes})" if case.envelopes else case.case_id


def _cell(text: str, href: str | None = None) -> str:
    body = html.escape(text)
    return f'<td><a href="{html.escape(href)}">{body}</a></td>' if href else f"<td>{body}</td>"


def html_report(report: RunReport) -> str:
    """The same report as a standalone HTML page, each case linked to its envelopes."""
    summary = [
        f"Cases: {len(report.cases)}; scored against a frozen answer key: {report.keyed_cases}",
        "Decisions: " + ", ".join(f"{k} {v}" for k, v in sorted(report.decisions.items())),
        f"Decided without a person: {_share(report.decisive_coverage)}",
        f"Citation accuracy: {_share(report.citation_accuracy)} of "
        f"{report.citations_checked} checked citations",
    ]
    m = report.metrics
    if m is not None:
        summary += [
            f"Decision accuracy: {_share(m.decision_accuracy)} of {m.cases}",
            f"False readies: {m.false_ready}",
        ]
    rows: list[str] = []
    for c in report.cases:
        miss = c.correct is False or bool(c.citations_missed)
        rows.append(
            f'<tr class="{"miss" if miss else ""}">'
            + _cell(c.case_id, c.envelopes)
            + _cell(c.status.value)
            + _cell(c.expected_status.value if c.expected_status else "no key")
            + _cell(", ".join(c.failing_rules) or "-")
            + _cell(", ".join(c.unresolved_rules) or "-")
            + _cell(", ".join(c.handoff_roles) or "-")
            + _cell(f"{c.citations_found}/{c.citations_checked}")
            + _cell("; ".join(c.citations_missed) or "-")
            + "</tr>"
        )
    title = f"Evaluation run: {report.split} split"
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title><style>"
        "body{font:14px system-ui,sans-serif;margin:2rem;color:#1a1a1a}"
        "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px;"
        "text-align:left}tr.miss{background:#fde8e8}</style></head><body>"
        f"<h1>{html.escape(title)}</h1>"
        f"<p><strong>SYNTHETIC.</strong> Projects {html.escape(', '.join(report.projects))}; "
        f"run at {report.run_at:%Y-%m-%d %H:%M} UTC.</p><ul>"
        + "".join(f"<li>{html.escape(line)}</li>" for line in summary)
        + "</ul><table><thead><tr><th>Case</th><th>Decision</th><th>Key</th>"
        "<th>Failing</th><th>Unresolved</th><th>Hand-off</th><th>Citations</th>"
        "<th>Citations not found</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></body></html>\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eval.run", description="Run the engine on an evaluation split and score it."
    )
    parser.add_argument("--split", required=True, choices=["dev", "calibration", "held_out"])
    parser.add_argument("--project", action="append", help="only this project of the split")
    parser.add_argument("--package", action="append", help="only this package")
    parser.add_argument("--documents", type=Path, default=DOCUMENTS)
    parser.add_argument("--keys", type=Path, default=KEYS)
    parser.add_argument("--out-dir", type=Path, default=REPORTS)
    parser.add_argument(
        "--publish",
        action="store_true",
        help="required for the sealed held-out split: its run is published as it is",
    )
    args = parser.parse_args(argv)
    if args.split == "held_out" and not args.publish:
        parser.error("the held-out split is sealed; run it only with --publish")
    split_projects = load_splits().projects(args.split)
    projects = [p.upper() for p in args.project] if args.project else split_projects
    outside = sorted(set(projects) - set(split_projects))
    if outside:
        parser.error(f"not in the {args.split} split: {', '.join(outside)}")
    stem = args.out_dir / args.split
    report = run_split(
        args.split,
        documents=args.documents,
        keys=args.keys,
        projects=projects,
        packages=args.package,
        envelope_dir=stem,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".json").write_text(report.model_dump_json(indent=2) + "\n", "utf-8")
    stem.with_suffix(".md").write_text(markdown(report), "utf-8")
    stem.with_suffix(".html").write_text(html_report(report), "utf-8")
    print(markdown(report))
    false_ready = report.metrics.false_ready if report.metrics else 0
    return 1 if false_ready else 0


if __name__ == "__main__":
    raise SystemExit(main())
