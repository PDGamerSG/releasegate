"""Shared fixtures: an app against a fresh SQLite file and local storage in tmp_path."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from releasegate_api.app import create_app
from releasegate_api.settings import ApiSettings


def make_settings(tmp_path: Path, **overrides: object) -> ApiSettings:
    """Settings that never reach a developer's real database or storage."""
    values: dict[str, object] = {
        "database_url": f"sqlite:///{tmp_path / 'api.sqlite3'}",
        "storage_backend": "local",
        "storage_dir": tmp_path / "objects",
        "cors_origins": ["http://localhost:3000"],
        "revision_comparison_enabled": False,
        "executive_brief_enabled": False,
        "release_evidence_enabled": False,
    }
    values.update(overrides)
    return ApiSettings.model_validate(values)


@pytest.fixture
def settings(tmp_path: Path) -> ApiSettings:
    return make_settings(tmp_path)


@pytest.fixture
def client(settings: ApiSettings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
