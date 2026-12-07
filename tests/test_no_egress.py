"""A package is assessed with no connection leaving the machine (RG-112).

Every way to resolve a host, connect or send a datagram is replaced by a guard that
refuses anything but an explicitly allowed loopback address and records the attempt.
The refusal is an ``OSError``, as a blocked network gives, so the engine's own error
handling runs. Each test then asserts that nothing was attempted.

* With the default settings the whole assessment, OCR included, opens no socket.
* With the local model provider, the only address contacted is the configured one.
* With the local provider configured and its server unreachable, the engine tries that
  address alone, never the Claude API, and still answers.
"""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pymupdf
import pytest

from releasegate_core.enums import DecisionStatus
from releasegate_core.policy import load_policy
from releasegate_docai.ingest import InputFile
from releasegate_worker.assess import PackageAssessment, assess_package

ROOT = Path(__file__).resolve().parents[1]
ALPHA = ROOT / "data" / "synthetic" / "ALPHA"
AS_OF = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)
PACKAGES = sorted(p.name for p in ALPHA.iterdir() if p.is_dir() and p.name != "project")


class EgressBlockedError(OSError):
    """What the guard raises: the network is not there."""


class Guard:
    def __init__(self) -> None:
        self.allowed: set[tuple[str, int]] = set()
        self.attempts: list[str] = []

    def refuse(self, target: object) -> EgressBlockedError:
        self.attempts.append(str(target))
        return EgressBlockedError(f"no route to {target}")


@pytest.fixture
def guard(monkeypatch: pytest.MonkeyPatch) -> Guard:
    state = Guard()
    connect = socket.socket.connect
    getaddrinfo = socket.getaddrinfo

    def guarded_connect(self: socket.socket, address: Any) -> None:
        if self.family == socket.AF_UNIX:
            return connect(self, address)
        if (address[0], address[1]) not in state.allowed:
            raise state.refuse(f"{address[0]}:{address[1]}")
        return connect(self, address)

    def guarded_resolve(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if not any(host == allowed for allowed, _ in state.allowed):
            raise state.refuse(host)
        return getaddrinfo(host, port, *args, **kwargs)

    def refuse_datagram(self: socket.socket, *args: Any, **kwargs: Any) -> int:
        raise state.refuse("datagram")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect)
    monkeypatch.setattr(socket.socket, "sendto", refuse_datagram)
    monkeypatch.setattr(socket, "getaddrinfo", guarded_resolve)
    return state


@pytest.fixture
def default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The settings of a fresh install, with a cloud key present to show it is unused."""
    for name in ("RG_LLM_MODE", "RG_LLM_PROVIDER", "RG_OLLAMA_URL", "RG_MODEL_LOCAL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-present-but-never-sent")


def _files(package: str, *, scans: bool) -> list[InputFile]:
    paths = sorted((ALPHA / "project").iterdir()) + sorted((ALPHA / package).iterdir())
    return [InputFile(p.name, p.read_bytes()) for p in paths if scans or "scanned" not in p.name]


def _assess(package: str, files: list[InputFile]) -> PackageAssessment:
    return assess_package(
        files,
        project_id="ALPHA",
        package_id=package,
        as_of=AS_OF,
        policy=load_policy(ROOT / "policies" / "alpha.yaml"),
        synthetic_data=True,
    )


def test_the_guard_refuses_and_records_an_outside_address(guard: Guard) -> None:
    with pytest.raises(OSError, match="no route"):
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    with pytest.raises(OSError, match="no route"):
        socket.getaddrinfo("api.anthropic.com", 443)
    assert guard.attempts == ["192.0.2.1", "api.anthropic.com"]


@pytest.mark.usefixtures("default_settings")
@pytest.mark.parametrize("package", PACKAGES)
def test_an_assessment_opens_no_connection(guard: Guard, package: str) -> None:
    assessment = _assess(package, _files(package, scans=False))
    assert assessment.decision in set(DecisionStatus)
    assert assessment.model_cost_usd == 0
    assert guard.attempts == []


@pytest.mark.usefixtures("default_settings")
def test_a_scanned_page_is_read_on_this_machine(guard: Guard) -> None:
    files = _files("SWGR-A", scans=True)
    assert any("scanned" in f.name for f in files)
    assessment = _assess("SWGR-A", files)
    assert assessment.decision in set(DecisionStatus)
    assert guard.attempts == []


class _LocalModel(BaseHTTPRequestHandler):
    """Stands in for Ollama on the loopback interface and finds nothing."""

    calls: ClassVar[int] = 0

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        type(self).calls += 1
        body = json.dumps(
            {
                "model": "granite4:micro",
                "message": {"role": "assistant", "content": "{}"},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 1,
                "eval_count": 1,
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


@pytest.fixture
def local_model() -> Iterator[tuple[str, int]]:
    _LocalModel.calls = 0
    server = HTTPServer(("127.0.0.1", 0), _LocalModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield ("127.0.0.1", server.server_port)
    finally:
        server.shutdown()
        server.server_close()


def _unfamiliar_quote() -> InputFile:
    """A synthetic quote whose labels the deterministic reader does not know, so the
    fallback extraction asks the model for its lead time."""
    document = pymupdf.open()
    page = document.new_page()
    lines = [
        "Quotation",
        "Quote no.: Q-7731",
        "Equipment: UPS-1 (synthetic)",
        "Fabrication allowance (weeks): 30-36",
        "Clock start: release to manufacture",
    ]
    for number, line in enumerate(lines):
        page.insert_text((72, 100 + 14 * number), line, fontsize=10)
    data: bytes = document.tobytes()
    return InputFile("supplier.pdf", data)


def _local_provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str) -> None:
    monkeypatch.setenv("RG_LLM_MODE", "live")
    monkeypatch.setenv("RG_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("RG_OLLAMA_URL", url)
    monkeypatch.setenv("RG_LLM_TIMEOUT_S", "5")
    monkeypatch.setenv("RG_CASSETTE_DIR", str(tmp_path / "cassettes"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-present-but-never-sent")


def test_the_local_model_is_the_only_address_contacted(
    guard: Guard,
    local_model: tuple[str, int],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    host, port = local_model
    _local_provider(monkeypatch, tmp_path, f"http://{host}:{port}")
    guard.allowed.add(local_model)
    assessment = _assess("UPS-1", [*_files("UPS-1", scans=False), _unfamiliar_quote()])
    assert _LocalModel.calls > 0
    assert assessment.model_cost_usd == 0
    assert guard.attempts == []


def test_an_unreachable_local_model_is_the_only_address_tried(
    guard: Guard, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _local_provider(monkeypatch, tmp_path, "http://ollama.private.example:11434")
    assessment = _assess("UPS-1", [*_files("UPS-1", scans=False), _unfamiliar_quote()])
    assert assessment.decision in set(DecisionStatus)
    assert guard.attempts
    assert set(guard.attempts) == {"ollama.private.example"}
