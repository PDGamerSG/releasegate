"""Shared fixtures. The synthetic projects are projected once per session."""

from __future__ import annotations

from pathlib import Path

import pytest

from releasegate_graph.model import Graph
from releasegate_graph.project import project_corpus, project_folder

SYNTHETIC = Path(__file__).resolve().parents[3] / "data" / "synthetic"


@pytest.fixture(scope="session")
def alpha() -> Graph:
    return project_folder(SYNTHETIC / "ALPHA")


@pytest.fixture(scope="session")
def alpha_beta() -> Graph:
    return project_corpus(SYNTHETIC, ["ALPHA", "BETA"])
