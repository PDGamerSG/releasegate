"""Every Alpha readiness verdict is stored with its inputs and replays identically.

Runs only when RG_TEST_DATABASE_URL points at Postgres, as CI's does.
"""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from releasegate_core.db import migrate
from releasegate_core.db.tenancy import Organization, Package, Project
from releasegate_core.db.verdicts import Verdict
from releasegate_core.enums import PackageType, ToolName
from releasegate_core.policy import Policy, load_policy
from releasegate_core.snapshot import snapshot_hash
from releasegate_rules.verdicts import readiness_snapshot, record_readiness, replay_readiness
from releasegate_worker.batch import run_project

ROOT = Path(__file__).resolve().parents[3]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


@pytest.fixture
def engine() -> Generator[Engine]:
    url = os.environ.get("RG_TEST_DATABASE_URL")
    if not url:
        pytest.skip("set RG_TEST_DATABASE_URL to run Postgres tests")
    migrate.downgrade(url, "base")
    migrate.upgrade(url, "head")
    engine = create_engine(url, future=True)
    yield engine
    engine.dispose()
    migrate.downgrade(url, "base")


def test_every_alpha_verdict_is_stored_and_replays_identically(engine: Engine) -> None:
    run = run_project(ALPHA, AS_OF, policies_dir=ROOT / "policies")
    with Session(engine) as session:
        session.add(Organization(id="org_alpha", name="Synthetic Org"))
        session.add(
            Project(
                id="prj_alpha",
                organization_id="org_alpha",
                code="ALPHA",
                name="Project Alpha (synthetic)",
                timezone="Asia/Kolkata",
                synthetic=True,
            )
        )
        session.flush()
        stored: list[str] = []
        for package in run.packages:
            assert package.records is not None
            session.add(
                Package(
                    id=f"pkg_{package.package_id.lower().replace('-', '_')}",
                    project_id="prj_alpha",
                    tag=package.package_id,
                    package_type=PackageType(package.package_type),
                    description=f"{package.package_id} (synthetic)",
                    synthetic=True,
                )
            )
            session.flush()
            verdict = record_readiness(
                session,
                package.readiness,
                package.records,
                _policy(),
                project_id="prj_alpha",
                package_id=f"pkg_{package.package_id.lower().replace('-', '_')}",
            )
            stored.append(verdict.id)
        session.commit()

        assert len(stored) == len(run.packages) == 6
        for verdict_id in stored:
            outcome = replay_readiness(session, verdict_id)
            assert outcome.snapshot_intact
            assert outcome.identical, outcome.differences

        verdicts = session.scalars(select(Verdict)).all()
        assert {v.tool for v in verdicts} == {ToolName.CHECK_RELEASE_READINESS}
        assert all(v.version == 1 for v in verdicts)
        assert all(v.input_snapshot_hash == snapshot_hash(v.input_snapshot) for v in verdicts)


def test_a_new_decision_supersedes_the_last_version(engine: Engine) -> None:
    run = run_project(ALPHA, AS_OF, policies_dir=ROOT / "policies", packages=["UPS-1"])
    [package] = run.packages
    assert package.records is not None
    with Session(engine) as session:
        session.add(Organization(id="org_alpha", name="Synthetic Org"))
        session.add(
            Project(
                id="prj_alpha",
                organization_id="org_alpha",
                code="ALPHA",
                name="Project Alpha (synthetic)",
                timezone="Asia/Kolkata",
                synthetic=True,
            )
        )
        session.flush()
        session.add(
            Package(
                id="pkg_ups_1",
                project_id="prj_alpha",
                tag="UPS-1",
                package_type=PackageType(package.package_type),
                description="UPS-1 (synthetic)",
                synthetic=True,
            )
        )
        session.flush()
        args = (package.readiness, package.records, _policy())
        first = record_readiness(session, *args, project_id="prj_alpha", package_id="pkg_ups_1")
        second = record_readiness(
            session, *args, project_id="prj_alpha", package_id="pkg_ups_1", cause="rerun"
        )
        session.commit()
        assert (first.version, second.version) == (1, 2)
        assert second.supersedes_id == first.id
        assert first.input_snapshot_hash == second.input_snapshot_hash
        assert readiness_snapshot(package.records, _policy())["records"]["package_id"] == "UPS-1"


def _policy() -> Policy:
    return load_policy(ROOT / "policies" / "alpha.yaml", relative_to=ROOT)
