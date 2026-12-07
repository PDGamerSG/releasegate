"""Assess one package's files in process, using the same engine as REST and MCP."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

from releasegate_core.drafts import DraftActionsResult
from releasegate_core.enums import EnvelopeStatus, PackageType, RuleStatus
from releasegate_core.evidence import Evidence
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import MAX_FILES, as_of_moment, folder_files
from releasegate_docai.ingest.folder import is_synthetic, package_folder
from releasegate_worker.assess import PackageAssessment, assess_package


def _as_of(text: str) -> datetime:
    try:
        try:
            day = date.fromisoformat(text)
        except ValueError:
            return as_of_moment(datetime.fromisoformat(text))
        return as_of_moment(day)
    except ValueError:
        raise argparse.ArgumentTypeError("use an ISO date or a timestamp with a zone") from None


def _citation(evidence: Evidence, names: dict[str, str]) -> str:
    doc_id = evidence.doc_id
    where = names.get(doc_id, doc_id) if doc_id else f"{evidence.kind.value} {evidence.source}"
    if evidence.page is not None:
        where += f" page {evidence.page}"
    elif evidence.row is not None:
        if evidence.sheet:
            where += f" sheet {evidence.sheet}"
        where += f" row {evidence.row}"
    elif evidence.locator:
        where += f" {evidence.locator}"
    return f'{where}: "{evidence.quote}"'


def _print_assessment(result: PackageAssessment) -> None:
    names = {file.doc_id: file.file_name for file in result.files if file.duplicate_of is None}
    print(f"Decision: {result.decision.value}")
    print(result.summary)
    for finding in result.readiness.findings:
        if finding.status is RuleStatus.PASS:
            continue
        print(f"{finding.rule} {finding.status.value}: {finding.detail}")
        for evidence in finding.evidence:
            print(f"  cites {_citation(evidence, names)}")
    for handoff in result.readiness.handoffs:
        print(f"Hand-off to {handoff.role.value}: {handoff.reason}")
        print(f"  Evidence needed: {handoff.evidence_needed}")

    if result.window is None:
        print(f"Release window: {result.window_error}")
    else:
        print(f"Release window: {result.window.summary}")
        for handoff in result.window.handoffs:
            print(f"Hand-off to {handoff.role.value}: {handoff.evidence_needed}")

    if result.drafts is None:
        print(f"Drafts: {result.drafts_error}")
    else:
        drafts = DraftActionsResult.model_validate(result.drafts.result)
        print("Drafts (unsent):")
        for draft in drafts.drafts:
            print(f"  {draft.kind.value} to {draft.to_role.value}: {draft.subject}")
            print(draft.body)
        for reason in drafts.withheld:
            print(f"  Withheld: {reason}")
        if not drafts.drafts and not drafts.withheld:
            print("  None.")
    if result.synthetic_data:
        print("SYNTHETIC DATA")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="releasegate")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check",
        help="assess a package from its files",
        epilog="Exit 0 for ready with a firm release window, 1 for any other assessment "
        "result (including a provisional window), or 2 for a usage error.",
    )
    check.add_argument("folder", type=Path, help="package folder, with shared files in project/")
    check.add_argument("--project-id", required=True, help="project policy id, e.g. ALPHA")
    check.add_argument("--package-id", required=True, help="package tag, e.g. SWGR-A")
    check.add_argument("--as-of", type=_as_of, help="ISO date or timestamp with a zone (today)")
    check.add_argument("--json", action="store_true", help="print the full assessment as JSON")
    check.add_argument("--package-type", type=PackageType, choices=list(PackageType))
    check.add_argument(
        "--owner-furnished",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="set the OFCI flag explicitly (otherwise use the package documents)",
    )
    check.add_argument("--synthetic-data", action="store_true", help="mark copied synthetic files")
    args = parser.parse_args(argv)
    project_id = args.project_id.strip()
    package_id = args.package_id.strip()
    if not project_id.replace("-", "").replace("_", "").isalnum():
        check.error(f"{project_id!r} is not a project id")
    if package_id in {"", ".", ".."} or any(char in package_id for char in "/\\:"):
        check.error(f"{package_id!r} is not a package tag")

    policies = Path(os.environ.get("RG_POLICIES_DIR") or "policies")
    policy_path = policies / f"{project_id.lower()}.yaml"
    if not policy_path.is_file():
        check.error(f"No release policy for {project_id!r}. Add {policy_path}.")
    try:
        policy = load_policy(policy_path, relative_to=policies.parent)
        files = folder_files(args.folder, package_id)
        if not files or any(not file.data for file in files):
            check.error("supply at least one document and remove any empty files")
        if len(files) > MAX_FILES:
            check.error(f"supply at most {MAX_FILES} files")
        synthetic = args.synthetic_data or is_synthetic(package_folder(args.folder, package_id))
        result = assess_package(
            files,
            project_id=project_id,
            package_id=package_id,
            as_of=args.as_of or as_of_moment(date.today()),
            policy=policy,
            package_type=args.package_type,
            synthetic_data=synthetic,
            owner_furnished=args.owner_furnished,
        )
    except (OSError, ValueError) as error:
        check.error(str(error))
    if args.json:
        print(result.model_dump_json(indent=2, by_alias=True))
    else:
        _print_assessment(result)
    if (
        result.decision is EnvelopeStatus.READY
        and result.window is not None
        and result.window.status is EnvelopeStatus.OK
    ):
        return 0
    return 1
