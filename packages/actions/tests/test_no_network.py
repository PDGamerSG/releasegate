"""No network call leaves the service when a draft is created (RG-101).

Drafting runs with every way to resolve a host, connect or send a datagram replaced by
a function that fails the test. A static check also keeps network and process libraries
out of the package, so no later change can add a way to send.
"""

from __future__ import annotations

import ast
import socket
from collections.abc import Callable
from pathlib import Path

import pytest

import releasegate_actions
from releasegate_actions.engine import draft_actions
from releasegate_core.drafts import DraftActionsResult
from releasegate_core.envelope import Envelope

from .conftest import (
    configuration_mismatch,
    missing_submittal,
    open_note,
    ready_assessment,
    request,
)

NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "asyncio",
        "ftplib",
        "http",
        "httpx",
        "imaplib",
        "poplib",
        "requests",
        "smtplib",
        "socket",
        "ssl",
        "subprocess",
        "urllib",
        "xmlrpc",
    }
)

SCENARIOS: dict[str, Callable[[], list[Envelope]]] = {
    "resubmittal and approval": lambda: [configuration_mismatch()],
    "rfi": lambda: [open_note(), missing_submittal()],
    "release letter": lambda: list(ready_assessment()),
    "partial release letter": lambda: list(ready_assessment(partial=True)),
    "withheld release letter": lambda: [*ready_assessment(), configuration_mismatch()],
}


@pytest.mark.usefixtures("no_network")
def test_the_guard_refuses_a_connection() -> None:
    with pytest.raises(AssertionError, match="network call"):
        socket.create_connection(("192.0.2.1", 25))
    with pytest.raises(AssertionError, match="network call"):
        socket.getaddrinfo("mail.example.com", 25)


@pytest.mark.usefixtures("no_network")
@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_drafting_opens_no_connection(scenario: str) -> None:
    result = draft_actions(request(*SCENARIOS[scenario]()), verified_assessment=True)
    drafts = DraftActionsResult.model_validate(result.result).drafts
    assert drafts
    assert all(d.status == "draft" for d in drafts)


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            roots.add(node.module.split(".")[0])
    return roots


def test_no_module_imports_a_network_or_process_library() -> None:
    package = Path(releasegate_actions.__file__).parent
    modules = sorted(package.glob("*.py"))
    assert {p.name for p in modules} >= {"calendar.py", "engine.py", "templates.py"}
    for path in modules:
        assert _imported_roots(path).isdisjoint(NETWORK_MODULES), path.name
