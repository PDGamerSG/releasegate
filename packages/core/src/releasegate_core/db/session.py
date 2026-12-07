"""Engine and session factories."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from releasegate_core.settings import get_settings


def make_engine(
    url: str | None = None, *, echo: bool | None = None, connect_timeout_s: int | None = None
) -> Engine:
    """An engine for ``url`` (default ``RG_DATABASE_URL``).

    ``connect_timeout_s`` bounds how long opening a Postgres connection may take, so a
    probe against a dead host fails in seconds instead of waiting for the OS timeout.
    Other drivers ignore it.
    """
    settings = get_settings()
    target = url or settings.database_url
    connect_args: dict[str, object] = {}
    if connect_timeout_s is not None and target.startswith("postgresql"):
        connect_args["connect_timeout"] = connect_timeout_s
    return create_engine(
        target,
        echo=settings.database_echo if echo is None else echo,
        hide_parameters=True,
        pool_pre_ping=True,
        future=True,
        connect_args=connect_args,
    )


@cache
def default_engine() -> Engine:
    return make_engine()


def session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or default_engine(), expire_on_commit=False)


@contextmanager
def session_scope(engine: Engine | None = None) -> Generator[Session]:
    """A session that commits on success and rolls back on any error."""
    session = session_factory(engine)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
