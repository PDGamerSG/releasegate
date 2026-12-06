"""Run the whole engine over one project folder, package by package.

For each package folder under ``<root>/<PROJECT>/`` (every folder but ``project/``, which
holds the documents shared by all packages) the batch:

1. ingests the package's files and the project's files into ``PackageRecords``
   (classification, extraction, the grounding guard, OCR for pages with no text layer);
2. decides release readiness (tool 6, rules R1 to R10) under ``policies/<project>.yaml``;
3. compares the controlling PO with the approved submittal (tool 3), for the
   attribute-by-attribute view;
4. computes the release window (tool 7) with the readiness verdict;

and then ranks every package of the project by release priority (tool 8). Each output is
the same ``releasegate/1.0`` envelope the MCP server and the REST API return. Nothing is
sent anywhere and nothing is stored: the result is one JSON document.

The batch never reads ``data/answer_keys``, ``data/labels`` or ``eval``: it sees only the
documents a user would upload.
"""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from releasegate_core.envelope import Envelope
from releasegate_core.ids import IdPrefix, new_id
from releasegate_core.policy import Policy, load_policy
from releasegate_core.records import PackageRecords
from releasegate_docai.ingest import ingest_folder
from releasegate_docai.ingest.pipeline import FileReport
from releasegate_rules.configuration import configuration_envelope, match_configuration
from releasegate_rules.controlling import resolve_controlling_records
from releasegate_rules.readiness import check_release_readiness
from releasegate_schedule.priority import PriorityInputError, rank_release_priority
from releasegate_schedule.window import WindowInputError, compute_release_window

PROJECT_FOLDER = "project"
"""The folder of documents shared by every package of a project."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PackageRun(_Model):
    """Every output of the engine for one package."""

    package_id: str
    package_type: str
    files: list[FileReport] = Field(default_factory=list[FileReport])
    """How each file was classified and read."""
    readiness: Envelope
    configuration: Envelope
    window: Envelope | None = None
    window_error: str | None = None
    """Why no window could be computed, when ``window`` is ``None``."""
    seconds: float
    records: PackageRecords | None = Field(default=None, exclude=True)
    """The records the envelopes were decided from; kept out of every dump, since a
    verdict store keeps them as its input snapshot (:mod:`releasegate_rules.verdicts`)."""


class ProjectRun(_Model):
    """One engine run over a project folder."""

    synthetic_data: bool
    project_id: str
    as_of: datetime
    policy_source: str | None
    packages: list[PackageRun]
    priority: Envelope | None = None
    seconds: float


def package_folders(project_dir: Path) -> list[Path]:
    """The package folders of a project folder, by name."""
    return sorted(p for p in project_dir.iterdir() if p.is_dir() and p.name != PROJECT_FOLDER)


def run_package(folder: Path, project_id: str, as_of: datetime, policy: Policy) -> PackageRun:
    """The engine's outputs for one package folder."""
    started = time.perf_counter()
    ingested = ingest_folder(folder, project_id, folder.name, as_of)
    records = ingested.records
    readiness = check_release_readiness(records, policy)
    controlling = resolve_controlling_records(records, policy)
    configuration = configuration_envelope(
        match_configuration(records, controlling, policy),
        run_id=new_id(IdPrefix.RUN),
        synthetic_data=records.synthetic_data or policy.synthetic,
    )
    window: Envelope | None = None
    window_error: str | None = None
    try:
        window = compute_release_window(records, policy, readiness=readiness)
    except WindowInputError as error:
        window_error = str(error)
    return PackageRun(
        package_id=records.package_id,
        package_type=records.package_type.value,
        files=list(ingested.files),
        readiness=readiness,
        configuration=configuration,
        window=window,
        window_error=window_error,
        seconds=round(time.perf_counter() - started, 2),
        records=records,
    )


def run_project(
    project_dir: Path | str,
    as_of: datetime,
    *,
    policies_dir: Path | str = "policies",
    packages: list[str] | None = None,
) -> ProjectRun:
    """Run the engine over every package of ``project_dir`` (or only ``packages``)."""
    started = time.perf_counter()
    root = Path(project_dir)
    project_id = root.name.upper()
    policies = Path(policies_dir)
    policy = load_policy(policies / f"{project_id.lower()}.yaml", relative_to=policies.parent)
    wanted = {p.upper() for p in packages} if packages else None
    runs = [
        run_package(folder, project_id, as_of, policy)
        for folder in package_folders(root)
        if wanted is None or folder.name.upper() in wanted
    ]
    envelopes = [e for run in runs for e in (run.readiness, run.window) if e is not None]
    priority: Envelope | None = None
    if envelopes:
        try:
            priority = rank_release_priority(envelopes)
        except PriorityInputError:
            priority = None
    return ProjectRun(
        synthetic_data=policy.synthetic or any(r.readiness.synthetic_data for r in runs),
        project_id=project_id,
        as_of=as_of,
        policy_source=policy.source,
        packages=runs,
        priority=priority,
        seconds=round(time.perf_counter() - started, 2),
    )


__all__ = [
    "PROJECT_FOLDER",
    "PackageRun",
    "ProjectRun",
    "package_folders",
    "run_package",
    "run_project",
]
