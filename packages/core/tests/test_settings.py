"""Core settings read hosted Postgres URLs with the installed driver."""

from __future__ import annotations

import pytest

from releasegate_core.settings import CoreSettings


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (
            "postgres://u:p@dpg-abc-a/releasegate",
            "postgresql+psycopg://u:p@dpg-abc-a/releasegate",
        ),
        (
            "postgresql://u:p@db.example:5432/rg?sslmode=require",
            "postgresql+psycopg://u:p@db.example:5432/rg?sslmode=require",
        ),
        (
            "postgresql+psycopg://u:p@localhost:55432/rg",
            "postgresql+psycopg://u:p@localhost:55432/rg",
        ),
        ("sqlite:///tmp/rg.sqlite3", "sqlite:///tmp/rg.sqlite3"),
    ],
)
def test_database_url_uses_psycopg(given: str, expected: str) -> None:
    assert CoreSettings(database_url=given).database_url == expected


def test_database_url_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_DATABASE_URL", "postgres://u:p@internal-host/rg")
    assert CoreSettings().database_url == "postgresql+psycopg://u:p@internal-host/rg"
