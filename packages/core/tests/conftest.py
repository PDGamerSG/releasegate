"""Shared fixtures. Database tests run only when RG_TEST_DATABASE_URL points at Postgres."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from sqlalchemy import Engine, create_engine

from releasegate_core.db import migrate

TEST_DATABASE_URL = os.environ.get("RG_TEST_DATABASE_URL")


@pytest.fixture
def pg_url() -> str:
    if not TEST_DATABASE_URL:
        pytest.skip("set RG_TEST_DATABASE_URL to run Postgres tests")
    return TEST_DATABASE_URL


@pytest.fixture
def migrated_engine(pg_url: str) -> Generator[Engine]:
    """A database migrated to head, reset to base afterwards."""
    migrate.downgrade(pg_url, "base")
    migrate.upgrade(pg_url, "head")
    engine = create_engine(pg_url, future=True)
    yield engine
    engine.dispose()
    migrate.downgrade(pg_url, "base")
