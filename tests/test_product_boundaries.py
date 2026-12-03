"""Product code must not see generator labels, answer keys or evaluation data.

AGENTS.md §3: code under ``packages/`` and ``apps/`` never reads ``data/answer_keys/`` or
``eval/``, and the product never imports the synthetic generator, whose scenario labels
would amount to built-in answers.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GENERATOR_PACKAGES = {"synth"}
FORBIDDEN_PATH_FRAGMENTS = ("answer_keys", "eval/cases", "eval/reports", "data/labels")


def _product_projects() -> list[Path]:
    projects = sorted(p.parent for p in ROOT.glob("packages/*/pyproject.toml"))
    projects += sorted(p.parent for p in ROOT.glob("apps/*/pyproject.toml"))
    return [p for p in projects if p.name not in GENERATOR_PACKAGES]


def _python_sources(project: Path) -> list[Path]:
    return sorted((project / "src").rglob("*.py"))


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def _string_literals(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


PRODUCT_SOURCES = [src for project in _product_projects() for src in _python_sources(project)]
ALL_SOURCES = sorted([*ROOT.glob("packages/*/src/**/*.py"), *ROOT.glob("apps/*/src/**/*.py")])


def test_product_projects_are_found() -> None:
    names = {p.name for p in _product_projects()}
    assert {"core", "docai", "rules", "schedule", "api", "mcp"} <= names
    assert "synth" not in names


@pytest.mark.parametrize("path", PRODUCT_SOURCES, ids=lambda p: str(p.relative_to(ROOT)))
def test_product_code_does_not_import_the_generator(path: Path) -> None:
    offending = {m for m in _imported_modules(path) if m.split(".")[0] == "releasegate_synth"}
    assert not offending, f"{path.relative_to(ROOT)} imports {sorted(offending)}"


@pytest.mark.parametrize("project", _product_projects(), ids=lambda p: p.name)
def test_product_projects_do_not_depend_on_the_generator(project: Path) -> None:
    data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies: list[str] = data["project"].get("dependencies", [])
    assert not [d for d in dependencies if d.startswith("releasegate-synth")]


@pytest.mark.parametrize("path", ALL_SOURCES, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_code_points_at_answer_keys_or_evaluation_data(path: Path) -> None:
    hits = [
        literal
        for literal in _string_literals(path)
        if any(fragment in literal for fragment in FORBIDDEN_PATH_FRAGMENTS)
    ]
    assert not hits, f"{path.relative_to(ROOT)} references {hits}"
