"""The local model provider: the same client, with the model served on this machine.

The transport is tested against a real HTTP server on the loopback interface that
answers like Ollama's ``/api/chat``, so the request it sends and the reply it reads are
both checked on the wire. No test reaches a model or leaves the machine.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest
from pydantic import BaseModel, Field

from releasegate_docai.llm.client import LlmSettings, ModelClient, Task, text_block
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.local import OllamaTransport
from releasegate_docai.llm.prompts import Prompt, parse_prompt

PROMPT = """---
id: classify
version: 3
task: classify
description: Decide which kind of project document a file is.
---
Classify the document.
"""


def prompt() -> Prompt:
    return parse_prompt(PROMPT.encode())


class Label(BaseModel):
    doc_type: str
    confidence: float = Field(ge=0, le=1)


class _Ollama(BaseHTTPRequestHandler):
    """Answers POST /api/chat with ``reply`` and keeps what it was sent."""

    received: ClassVar[list[dict[str, Any]]] = []
    paths: ClassVar[list[str]] = []
    status: ClassVar[int] = 200
    reply: ClassVar[dict[str, Any]] = {}

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        type(self).received.append(json.loads(self.rfile.read(length)))
        type(self).paths.append(self.path)
        body = json.dumps(type(self).reply).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


def _reply(content: str, done_reason: str = "stop") -> dict[str, Any]:
    return {
        "model": "qwen3:4b",
        "message": {"role": "assistant", "content": content},
        "done": True,
        "done_reason": done_reason,
        "prompt_eval_count": 812,
        "eval_count": 41,
    }


@pytest.fixture
def ollama() -> Iterator[str]:
    _Ollama.received = []
    _Ollama.paths = []
    _Ollama.status = 200
    _Ollama.reply = _reply('{"doc_type": "po", "confidence": 0.9}')
    server = HTTPServer(("127.0.0.1", 0), _Ollama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def local_client(tmp_path: Path, url: str, mode: str = "live", **settings: Any) -> ModelClient:
    return ModelClient(
        LlmSettings.model_validate(
            {
                "llm_mode": mode,
                "llm_provider": "ollama",
                "ollama_url": url,
                "cassette_dir": tmp_path / "cassettes",
                **settings,
            }
        )
    )


def classify(client: ModelClient) -> Any:
    return client.call(prompt(), content=[text_block("PURCHASE ORDER 4471")], output=Label)


def test_the_local_provider_uses_one_local_model_for_every_task() -> None:
    settings = LlmSettings(llm_provider="ollama", model_local="granite3.3:2b")
    assert {settings.model_for(task) for task in Task} == {"granite3.3:2b"}
    assert LlmSettings().llm_provider == "anthropic"
    assert LlmSettings().model_for(Task.EXTRACT) == "claude-sonnet-5-5"


def test_the_provider_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("RG_OLLAMA_URL", "http://ollama:11434")
    monkeypatch.setenv("RG_MODEL_LOCAL", "qwen3:8b")
    settings = LlmSettings()
    assert settings.ollama_url == "http://ollama:11434"
    assert settings.model_for(Task.CLASSIFY) == "qwen3:8b"


def test_the_request_carries_the_prompt_the_text_and_the_schema(
    tmp_path: Path, ollama: str
) -> None:
    classify(local_client(tmp_path, ollama, ollama_num_ctx=8192))
    assert _Ollama.paths == ["/api/chat"]
    sent = _Ollama.received[0]
    assert sent["model"] == "qwen3:4b"
    assert sent["messages"] == [
        {"role": "system", "content": "Classify the document."},
        {"role": "user", "content": "PURCHASE ORDER 4471"},
    ]
    assert sent["stream"] is False
    assert sent["think"] is False
    assert set(sent["format"]["required"]) == {"doc_type", "confidence"}
    assert sent["format"]["additionalProperties"] is False
    assert sent["options"]["temperature"] == 0
    assert sent["options"]["num_ctx"] == 8192
    assert sent["options"]["num_predict"] > 0


def test_a_local_call_returns_typed_data_metered_at_no_api_cost(
    tmp_path: Path, ollama: str
) -> None:
    client = local_client(tmp_path, ollama)
    result = classify(client)
    assert result.data == Label(doc_type="po", confidence=0.9)
    usage = result.usage
    assert usage.model == "ollama/qwen3:4b"
    assert (usage.input_tokens, usage.output_tokens) == (812, 41)
    assert usage.cost_usd == 0
    assert usage.cached is False
    assert client.meter.records == [usage]


def test_a_local_recording_replays_with_the_server_stopped(tmp_path: Path, ollama: str) -> None:
    recorded = classify(local_client(tmp_path, ollama, mode="record"))
    replayed = classify(local_client(tmp_path, "http://127.0.0.1:9", mode="replay"))
    assert replayed.data == recorded.data
    assert replayed.usage.cached is True
    assert replayed.usage.model == "ollama/qwen3:4b"


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (_reply('{"doc_type": "po", "confid', done_reason="length"), "cut off"),
        (_reply("It looks like a purchase order."), "does not match Label"),
        (_reply('{"doc_type": "po", "confidence": 7}'), "does not match Label"),
        ({"done": True}, "call failed"),
    ],
)
def test_an_unusable_local_reply_is_an_error_not_a_guess(
    tmp_path: Path, ollama: str, reply: dict[str, Any], message: str
) -> None:
    _Ollama.reply = reply
    with pytest.raises(ModelError, match=message):
        classify(local_client(tmp_path, ollama))


def test_a_server_error_is_a_model_error(tmp_path: Path, ollama: str) -> None:
    _Ollama.status = 500
    _Ollama.reply = {"error": "model 'qwen3:4b' not found"}
    client = local_client(tmp_path, ollama)
    with pytest.raises(ModelError, match="qwen3:4b call failed"):
        classify(client)
    assert len(client.meter.records) == 1
    assert client.meter.records[0].cost_usd == 0


def test_no_server_is_a_model_error_and_nothing_else_is_tried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-used")
    client = local_client(tmp_path, "http://127.0.0.1:9", llm_timeout_s=2)
    with pytest.raises(ModelError, match="qwen3:4b call failed"):
        classify(client)


def test_only_text_is_sent_to_the_local_model() -> None:
    transport = OllamaTransport("http://127.0.0.1:9", timeout_s=1, num_ctx=4096)
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": ""}}
    params: dict[str, Any] = {
        "model": "qwen3:4b",
        "max_tokens": 64,
        "system": "s",
        "messages": [{"role": "user", "content": [image]}],
        "output_config": {"format": {"type": "json_schema", "schema": {}}},
    }
    with pytest.raises(ModelError, match="text"):
        transport.send(params)


@pytest.mark.parametrize("url", ["ftp://127.0.0.1/x", "file:///etc/hosts", "127.0.0.1:11434"])
def test_the_server_address_must_be_http(url: str) -> None:
    with pytest.raises(ValueError, match="http"):
        OllamaTransport(url, timeout_s=1, num_ctx=4096)
