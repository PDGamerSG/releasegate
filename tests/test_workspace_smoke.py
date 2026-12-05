"""Smoke test: every workspace member installs and imports."""

import importlib

import pytest

MEMBERS = [
    "releasegate_core",
    "releasegate_actions",
    "releasegate_docai",
    "releasegate_rules",
    "releasegate_schedule",
    "releasegate_connectors",
    "releasegate_api",
    "releasegate_mcp",
    "releasegate_worker",
    "releasegate_synth",
]


@pytest.mark.parametrize("module_name", MEMBERS)
def test_member_imports_with_version(module_name: str) -> None:
    module = importlib.import_module(module_name)
    assert module.__doc__, f"{module_name} needs a docstring stating its purpose"
    assert module.__version__ == "0.1.0"
