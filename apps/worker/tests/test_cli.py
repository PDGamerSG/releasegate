"""Exercise the installed command on the same Alpha variants as the MCP demo."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from pymupdf import open as open_pdf

from scripts.demo_switchgear import ALPHA, AS_OF, ROOT, SCANNED_COPY, VARIANTS


def _check(folder: Path, *args: str, project: str = "ALPHA") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "releasegate",
            "check",
            str(folder),
            "--project-id",
            project,
            "--package-id",
            folder.name,
            *args,
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize(("variant", "story", "leave_out", "expected"), VARIANTS)
def test_switchgear_decisions(
    tmp_path: Path, variant: str, story: str, leave_out: tuple[str, ...], expected: str
) -> None:
    folder = tmp_path / "SWGR-A"
    shutil.copytree(
        ALPHA / folder.name,
        folder,
        ignore=shutil.ignore_patterns(*(f"*{part}*" for part in (*leave_out, SCANNED_COPY))),
    )
    shutil.copytree(ALPHA / "project", tmp_path / "project")
    shutil.copyfile(ALPHA / "manifest.json", tmp_path / "manifest.json")

    result = _check(folder, "--as-of", AS_OF)
    assert result.returncode == 1, (story, result.stderr)
    assert f"Decision: {expected}" in result.stdout
    assert "Release window:" in result.stdout
    assert result.stdout.rstrip().endswith("SYNTHETIC DATA")
    if variant == "approved":
        assert "Provisional deadline" in result.stdout
    if variant == "changed":
        assert "R5 fail" in result.stdout
        assert 'PO-ALPHA-1001_rev3.pdf page 1: "4000 A"' in result.stdout
        assert '262300-003_RevB_reviewed.pdf page 2: "3200 A"' in result.stdout
        assert "Hand-off to engineer_of_record" in result.stdout
        assert "resubmittal_request to supplier" in result.stdout
    if variant == "unreviewed":
        assert "R2 unresolved" in result.stdout
        assert "Hand-off to document_controller" in result.stdout


def test_partial_release_produces_json_and_exits_one() -> None:
    result = _check(ALPHA / "SWGR-B", "--as-of", "2026-12-07", "--json")
    assert result.returncode == 1, result.stderr
    payload = json.loads(result.stdout)
    assert payload["decision"] == "ready_partial"
    assert payload["synthetic_data"] is True
    assert payload["readiness"]["schema"] == "releasegate/1.0"
    assert payload["window"] is not None
    assert payload["drafts"] is not None


def test_ready_with_a_firm_window_exits_zero() -> None:
    result = _check(ALPHA / "UPS-1", "--as-of", "2026-08-12", "--json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["decision"] == "ready"
    assert payload["window"]["status"] == "ok"


@pytest.mark.parametrize("cause", ["quote_expired", "ros_date_conflict"])
def test_ready_with_a_provisional_window_exits_one(tmp_path: Path, cause: str) -> None:
    folder = ALPHA / "UPS-1"
    as_of = "2026-12-07"
    if cause == "ros_date_conflict":
        folder = tmp_path / folder.name
        shutil.copytree(ALPHA / folder.name, folder)
        shutil.copytree(
            ALPHA / "project", tmp_path / "project", ignore=shutil.ignore_patterns("*.xer", "*.xml")
        )
        for day in ("2027-03-01", "2027-04-01"):
            (folder / f"schedule-{day}.xml").write_text(
                f"""<!-- SYNTHETIC TEST DOCUMENT -->
<Project xmlns="http://schemas.microsoft.com/project">
 <Tasks><Task><UID>71</UID><ID>71</ID><Name>UPS-1 Required on site</Name>
 <Milestone>1</Milestone><ConstraintType>7</ConstraintType>
 <ConstraintDate>{day}T08:00:00</ConstraintDate>
 </Task></Tasks>
</Project>""",
                encoding="utf-8",
            )
        as_of = "2026-08-12"

    result = _check(folder, "--as-of", as_of, "--json", "--synthetic-data")

    assert result.stdout, result.stderr
    payload = json.loads(result.stdout)
    assert payload["decision"] == "ready"
    assert payload["window"]["status"] == "needs_human"
    assert payload["window"]["summary"].startswith("Provisional")
    assert any(f["code"] == cause for f in payload["window"]["findings"])
    assert result.returncode == 1


@pytest.mark.parametrize("explicit", [False, True])
def test_owner_furnished_order_requires_owner_approval(tmp_path: Path, explicit: bool) -> None:
    folder = tmp_path / "SWGR-A"
    shutil.copytree(
        ALPHA / folder.name, folder, ignore=shutil.ignore_patterns("*rev3*", SCANNED_COPY)
    )
    shutil.copytree(ALPHA / "project", tmp_path / "project")
    args = ["--as-of", AS_OF, "--json", "--synthetic-data"]
    if explicit:
        args.append("--owner-furnished")
    else:
        order = next(folder.glob("*rev2.pdf"))
        with open_pdf(order) as pdf:
            pdf[0].insert_text((60, 750), "OFCI - Owner Furnished Contractor Installed")
            new_bytes = pdf.tobytes()
        order.write_bytes(new_bytes)

    result = _check(folder, *args)

    assert result.returncode == 1, (result.stderr, result.stdout[:300])
    out = json.loads(result.stdout)
    assert out["synthetic_data"] is True
    assert out["decision"] == "blocked"
    assert any(f["code"] == "R6.role_missing" for f in out["readiness"]["findings"])
    assert any(h["role"] == "owner_representative" for h in out["readiness"]["handoffs"])
    if not explicit:
        assert "owner-furnished" in out["summary"]
        evidence = [e for f in out["readiness"]["findings"] for e in f["evidence"]]
        assert any(e.get("bbox") and "OFCI - Owner Furnished" in e["quote"] for e in evidence)


def test_as_of_defaults_to_today() -> None:
    today = date.today()
    result = _check(ALPHA / "UPS-1", "--json")
    assert result.returncode in (0, 1), result.stderr
    assert json.loads(result.stdout)["as_of"][:10] in {today.isoformat(), date.today().isoformat()}


@pytest.mark.parametrize("args", [(), ("--as-of", "2026-12-07T12:00:00")])
def test_usage_errors_exit_two(tmp_path: Path, args: tuple[str, ...]) -> None:
    result = _check(tmp_path / "SWGR-A", *args)
    assert result.returncode == 2
    assert not result.stdout
    assert "error:" in result.stderr


def test_missing_policy_is_a_usage_error() -> None:
    result = _check(ALPHA / "UPS-1", project="UNKNOWN")
    assert result.returncode == 2
    assert "No release policy" in result.stderr
