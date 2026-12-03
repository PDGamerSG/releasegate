from sqlalchemy import create_engine, inspect, text

from releasegate_core.db import migrate


def current_revision(url: str) -> str | None:
    engine = create_engine(url)
    with engine.connect() as connection:
        if not inspect(connection).has_table("alembic_version"):
            return None
        return connection.execute(text("select version_num from alembic_version")).scalar()


def test_upgrade_downgrade_round_trip(pg_url: str) -> None:
    migrate.downgrade(pg_url, "base")
    migrate.upgrade(pg_url, "head")
    head = current_revision(pg_url)
    assert head is not None
    migrate.downgrade(pg_url, "base")
    assert current_revision(pg_url) is None
    migrate.upgrade(pg_url, "head")
    assert current_revision(pg_url) == head
    migrate.downgrade(pg_url, "base")


def test_cli_reports_history() -> None:
    assert migrate.main(["history"]) == 0
