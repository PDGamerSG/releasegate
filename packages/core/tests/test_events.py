from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from releasegate_core.db.events import Event
from releasegate_core.db.tenancy import Organization, Project
from releasegate_core.ids import IdPrefix, new_id


def seed_event(engine: Engine) -> str:
    with Session(engine) as session:
        session.add(Organization(id="org_test", name="Synthetic Org"))
        session.add(
            Project(
                id="prj_test",
                organization_id="org_test",
                code="ALPHA",
                name="Alpha (synthetic)",
                timezone="Asia/Kolkata",
                synthetic=True,
            )
        )
        session.flush()
        event = Event(
            id=new_id(IdPrefix.EVENT),
            project_id="prj_test",
            event_type="document_added",
            occurred_at=datetime(2026, 12, 3, tzinfo=UTC),
            payload={"doc_id": "doc_abc"},
        )
        session.add(event)
        session.commit()
        return event.id


def test_events_can_be_appended_in_sequence(migrated_engine: Engine) -> None:
    first = seed_event(migrated_engine)
    with Session(migrated_engine) as session:
        session.add(
            Event(
                id=new_id(IdPrefix.EVENT),
                project_id="prj_test",
                event_type="verdict_recorded",
                occurred_at=datetime(2026, 12, 3, 1, tzinfo=UTC),
            )
        )
        session.commit()
        rows = session.execute(text("select id from events order by sequence")).scalars().all()
    assert rows[0] == first
    assert len(rows) == 2


@pytest.mark.parametrize(
    "statement",
    [
        "update events set event_type = 'tampered'",
        "delete from events",
        "truncate events cascade",
    ],
)
def test_events_cannot_be_changed(migrated_engine: Engine, statement: str) -> None:
    seed_event(migrated_engine)
    with migrated_engine.connect() as connection, pytest.raises(DBAPIError, match="append-only"):
        connection.execute(text(statement))
    with migrated_engine.connect() as connection:
        assert connection.execute(text("select count(*) from events")).scalar() == 1
