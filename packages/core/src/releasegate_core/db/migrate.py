"""Run Alembic migrations programmatically or from the command line.

python -m releasegate_core.db.migrate upgrade            # to head
python -m releasegate_core.db.migrate downgrade base
python -m releasegate_core.db.migrate current
"""

from __future__ import annotations

import argparse

from alembic import command
from alembic.config import Config

from releasegate_core.settings import get_settings

SCRIPT_LOCATION = "releasegate_core.db:migrations"


def alembic_config(url: str | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", SCRIPT_LOCATION)
    config.set_main_option("sqlalchemy.url", url or get_settings().database_url)
    return config


def upgrade(url: str | None = None, revision: str = "head") -> None:
    command.upgrade(alembic_config(url), revision)


def downgrade(url: str | None = None, revision: str = "base") -> None:
    command.downgrade(alembic_config(url), revision)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ReleaseGate database migrations")
    parser.add_argument("action", choices=["upgrade", "downgrade", "current", "history"])
    parser.add_argument("revision", nargs="?", default=None)
    parser.add_argument("--url", default=None, help="database URL (default: RG_DATABASE_URL)")
    args = parser.parse_args(argv)
    config = alembic_config(args.url)
    match args.action:
        case "upgrade":
            command.upgrade(config, args.revision or "head")
        case "downgrade":
            command.downgrade(config, args.revision or "base")
        case "current":
            command.current(config)
        case _:
            command.history(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
