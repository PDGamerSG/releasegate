from sqlalchemy import Engine
from sqlalchemy.orm import Session

from releasegate_core.db.tenancy import Organization, Package, Project
from releasegate_core.db.verdict_store import latest_verdict, record_verdict, replay_verdict
from releasegate_core.enums import PackageType, ToolName

from .test_replay import SNAPSHOT, decide


def seed(session: Session) -> None:
    session.add(Organization(id="org_t", name="Synthetic Org"))
    session.add(
        Project(
            id="prj_t",
            organization_id="org_t",
            code="ALPHA",
            name="Alpha (synthetic)",
            timezone="Asia/Kolkata",
            synthetic=True,
        )
    )
    session.flush()
    session.add(
        Package(
            id="pkg_t",
            project_id="prj_t",
            tag="SWGR-A",
            package_type=PackageType.SWITCHGEAR,
            description="480 V switchgear (synthetic)",
            synthetic=True,
        )
    )
    session.flush()


def test_versions_increment_and_supersede(migrated_engine: Engine) -> None:
    with Session(migrated_engine) as session:
        seed(session)
        first = record_verdict(
            session,
            envelope=decide(SNAPSHOT),
            project_id="prj_t",
            package_id="pkg_t",
            snapshot=SNAPSHOT,
        )
        changed = {**SNAPSHOT, "submittal_frame": "4000AF"}
        second = record_verdict(
            session,
            envelope=decide(changed),
            project_id="prj_t",
            package_id="pkg_t",
            snapshot=changed,
            cause="evt_resubmittal_approved",
        )
        session.commit()
        assert (first.version, second.version) == (1, 2)
        assert second.supersedes_id == first.id
        latest = latest_verdict(session, "pkg_t", ToolName.MATCH_CONFIGURATION)
        assert latest is not None
        assert latest.id == second.id
        assert latest.status.value == "ok"


def test_every_stored_verdict_replays_identically(migrated_engine: Engine) -> None:
    with Session(migrated_engine) as session:
        seed(session)
        verdict = record_verdict(
            session,
            envelope=decide(SNAPSHOT),
            project_id="prj_t",
            package_id="pkg_t",
            snapshot=SNAPSHOT,
        )
        session.commit()
        result = replay_verdict(session, verdict.id, decide)
    assert result.identical, result.differences
