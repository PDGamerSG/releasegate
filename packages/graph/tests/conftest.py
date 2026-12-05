"""Shared fixtures. The synthetic projects are projected once per session; Neo4j tests
run only when RG_TEST_NEO4J_URI points at a database that may be cleared."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr

from releasegate_graph.model import Graph
from releasegate_graph.project import project_corpus, project_folder
from releasegate_graph.settings import GraphSettings
from releasegate_graph.store import GraphStore

SYNTHETIC = Path(__file__).resolve().parents[3] / "data" / "synthetic"


@pytest.fixture(scope="session")
def alpha() -> Graph:
    return project_folder(SYNTHETIC / "ALPHA")


@pytest.fixture(scope="session")
def alpha_beta() -> Graph:
    return project_corpus(SYNTHETIC, ["ALPHA", "BETA"])


@pytest.fixture
def store() -> Iterator[GraphStore]:
    uri = os.environ.get("RG_TEST_NEO4J_URI")
    if not uri:
        pytest.skip("set RG_TEST_NEO4J_URI to run Neo4j tests")
    settings = GraphSettings(
        neo4j_uri=uri,
        neo4j_user=os.environ.get("RG_TEST_NEO4J_USER", "neo4j"),
        neo4j_password=SecretStr(os.environ.get("RG_TEST_NEO4J_PASSWORD", "releasegate-dev-only")),
    )
    found = GraphStore.from_settings(settings)
    assert found is not None
    found.wait(60)
    found.clear()
    found.ensure_schema()
    try:
        yield found
    finally:
        found.clear()
        found.close()
