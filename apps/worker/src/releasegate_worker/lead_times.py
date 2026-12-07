"""Lead-time ranges over a folder of projects (``estimate_lead_time``, RG-208).

Every package folder of every project folder under the root is ingested exactly as a
user's upload would be, and the quotes found are pooled into ranges by equipment type
and basis. A folder is a project when it holds a ``project/`` folder of shared files.
Nothing but the documents is read: no policy, no answer key and no evaluation case.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from releasegate_core.enums import PackageType
from releasegate_core.lead_time import (
    MAX_LEAD_TIME_RECORDS,
    LeadTimeRequest,
    LeadTimeResult,
    PackageRef,
)
from releasegate_core.records import PackageRecords
from releasegate_docai.ingest import ingest_folder
from releasegate_schedule.lead_time import BackTest, back_test, estimate_lead_time
from releasegate_worker.batch import PROJECT_FOLDER, package_folders


def project_folders(root: Path) -> list[Path]:
    """The project folders under ``root``, by name. ``root`` itself may be one project."""
    if (root / PROJECT_FOLDER).is_dir():
        return [root]
    return sorted(p for p in root.iterdir() if (p / PROJECT_FOLDER).is_dir())


def corpus_records(
    root: Path | str,
    as_of: datetime,
    *,
    on_package: Callable[[PackageRecords], None] | None = None,
) -> list[PackageRecords]:
    """Ingest every package of every project under ``root``."""
    found: list[PackageRecords] = []
    for project in project_folders(Path(root)):
        for folder in package_folders(project):
            if len(found) == MAX_LEAD_TIME_RECORDS:
                raise ValueError(f"more than {MAX_LEAD_TIME_RECORDS} packages under {root}")
            records = ingest_folder(folder, project.name.upper(), folder.name, as_of).records
            found.append(records)
            if on_package is not None:
                on_package(records)
    if not found:
        raise ValueError(f"no project folder with packages under {root}")
    return found


def corpus_lead_times(
    root: Path | str,
    as_of: datetime,
    *,
    package_type: PackageType | None = None,
    target: PackageRef | None = None,
    on_package: Callable[[PackageRecords], None] | None = None,
) -> LeadTimeResult:
    """Lead-time ranges from the quotes of every package under ``root``."""
    records = corpus_records(root, as_of, on_package=on_package)
    return estimate_lead_time(
        LeadTimeRequest(records=records, as_of=as_of, package_type=package_type, target=target)
    )


def corpus_back_test(
    root: Path | str,
    as_of: datetime,
    *,
    package_type: PackageType | None = None,
    on_package: Callable[[PackageRecords], None] | None = None,
) -> BackTest:
    """Hold each project under ``root`` out in turn and check its quotes against the others."""
    records = corpus_records(root, as_of, on_package=on_package)
    return back_test(LeadTimeRequest(records=records, as_of=as_of, package_type=package_type))
