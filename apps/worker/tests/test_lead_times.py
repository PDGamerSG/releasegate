"""Lead-time ranges over project folders, on synthetic Project Alpha.

Expectations are read from the Alpha quotes themselves, never from data/answer_keys or
eval. Two packages are copied into a temporary root so the run reads no scanned page.
"""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from releasegate_core.enums import ClockBasis, PackageType, WeekType
from releasegate_core.lead_time import LeadTimePosition, LeadTimeStatus, PackageRef
from releasegate_worker.__main__ import main
from releasegate_worker.lead_times import corpus_lead_times, corpus_records, project_folders

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC = ROOT / "data" / "synthetic"
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A folder of projects holding Alpha's shared files and two of its packages."""
    folder = tmp_path_factory.mktemp("projects")
    for name in ("project", "UPS-1", "GEN-1"):
        shutil.copytree(SYNTHETIC / "ALPHA" / name, folder / "ALPHA" / name)
    # The manifest is what labels the copied files as synthetic.
    shutil.copy(SYNTHETIC / "ALPHA" / "manifest.json", folder / "ALPHA" / "manifest.json")
    (folder / "notes").mkdir()
    return folder


def test_a_project_is_a_folder_with_shared_files(root: Path) -> None:
    assert [p.name for p in project_folders(root)] == ["ALPHA"]
    assert project_folders(root / "ALPHA") == [root / "ALPHA"]
    assert {"ALPHA", "BETA", "GAMMA"} <= {p.name for p in project_folders(SYNTHETIC)}


def test_each_package_is_ingested_with_its_quote(root: Path) -> None:
    seen: list[str] = []
    records = corpus_records(root, AS_OF, on_package=lambda r: seen.append(r.package_id))
    assert seen == ["GEN-1", "UPS-1"]
    by_package = {r.package_id: r for r in records}
    assert by_package["UPS-1"].package_type is PackageType.UPS
    assert by_package["UPS-1"].synthetic_data is True
    (quote,) = by_package["UPS-1"].quotes
    assert quote.lead_time_min_weeks is not None
    assert quote.lead_time_max_weeks is not None
    # Printed in the UPS-1 quote: 24-28 calendar weeks after release to manufacture.
    assert (quote.lead_time_min_weeks.value, quote.lead_time_max_weeks.value) == (24, 28)
    assert quote.lead_time_max_weeks.evidence.page == 1


def test_one_quote_of_a_type_gives_no_range(root: Path) -> None:
    result = corpus_lead_times(root, AS_OF, package_type=PackageType.UPS)
    (found,) = result.ranges
    assert found.status is LeadTimeStatus.NEEDS_HUMAN
    assert (found.package_type, found.clock_basis, found.week_type) == (
        PackageType.UPS,
        ClockBasis.FROM_RELEASE,
        WeekType.CALENDAR,
    )
    assert found.plan_for is None
    assert found.handoff is not None
    (listed,) = found.quotes
    assert (listed.min_weeks, listed.max_weeks) == (Decimal("24"), Decimal("28"))
    assert listed.evidence[0].sha256
    assert result.synthetic_data is True


def test_the_target_package_is_compared(root: Path) -> None:
    target = PackageRef(project_id="ALPHA", package_id="UPS-1")
    result = corpus_lead_times(root, AS_OF, target=target)
    assert result.comparison is not None
    assert result.comparison.position is LeadTimePosition.NO_HISTORY
    assert result.comparison.quoted is not None
    assert result.comparison.quoted.max_weeks == Decimal("28")
    assert all(q.package_id != "UPS-1" for r in result.ranges for q in r.quotes)


def test_an_empty_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no project folder"):
        corpus_records(tmp_path, AS_OF)


def test_the_command_writes_the_ranges(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "lead-times.json"
    code = main(
        [
            "lead-times",
            str(root),
            "--as-of",
            "2026-12-07",
            "--target",
            "alpha/UPS-1",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    written = json.loads(out.read_text())
    assert written["synthetic_data"] is True
    assert written["comparison"]["package_id"] == "UPS-1"
    assert [r["package_type"] for r in written["ranges"]] == ["generator"]
    progress = capsys.readouterr().err
    assert "ALPHA UPS-1: 1 quote(s)" in progress
    assert "needs_human:" in progress
    assert "no_history:" in progress


def test_the_command_refuses_a_malformed_target(root: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["lead-times", str(root), "--as-of", "2026-12-07", "--target", "UPS-1"])
    assert exit_info.value.code == 2


def test_the_back_test_command_reports_nothing_to_test_for_one_project(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["lead-times", str(root), "--as-of", "2026-12-07", "--back-test"]) == 0
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert report == {
        "groups": [],
        "quotes": 0,
        "inside": 0,
        "within_plan": 0,
        "not_tested": 0,
        "synthetic_data": True,
    }
    assert "0 of 0 quotes fell inside the range of the other projects" in captured.err
