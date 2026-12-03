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


def test_migrations_match_the_models(pg_url: str) -> None:
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from releasegate_core.db.models import Base

    migrate.downgrade(pg_url, "base")
    migrate.upgrade(pg_url, "head")
    engine = create_engine(pg_url)
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()
    migrate.downgrade(pg_url, "base")
    assert diff == [], f"models and migrations differ: {diff}"


def test_foundation_tables_exist_after_upgrade(pg_url: str) -> None:
    migrate.downgrade(pg_url, "base")
    migrate.upgrade(pg_url, "head")
    engine = create_engine(pg_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    migrate.downgrade(pg_url, "base")
    assert {
        "organizations",
        "users",
        "memberships",
        "projects",
        "packages",
        "documents",
        "project_documents",
        "document_pages",
        "purchase_orders",
        "po_revisions",
        "po_lines",
        "submittals",
        "submittal_revisions",
        "transmittals",
        "stamps",
        "review_notes",
        "note_closures",
        "authority_entries",
        "delegations",
        "contract_clauses",
        "addenda",
        "release_authorizations",
        "commercial_status",
        "quotes",
        "calendars",
        "schedule_activities",
        "extractions",
        "events",
        "runs",
        "verdicts",
    } <= tables
