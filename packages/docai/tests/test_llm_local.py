"""The local model provider: the same client, with the model served on this machine.

The transport is tested against a real HTTP server on the loopback interface that
answers like Ollama's ``/api/chat``, so the request it sends and the reply it reads are
both checked on the wire. No test reaches a model or leaves the machine.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest
from pydantic import BaseModel, Field

from releasegate_docai.ingest import InputFile, ingest_documents
from releasegate_docai.llm.client import LlmSettings, ModelClient, Task, text_block
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.local import OllamaTransport
from releasegate_docai.llm.prompts import Prompt, parse_prompt
from releasegate_docai.pages import read_pdf

from .conftest import text_pdf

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
    spans: ClassVar[dict[str, Any] | None] = None
    """When set, the reply is built from the requested schema: each asked field that has
    a span here gets it, as a model that found those printed lines would answer."""

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        sent = json.loads(self.rfile.read(length))
        type(self).received.append(sent)
        type(self).paths.append(self.path)
        reply = type(self).reply
        spans = type(self).spans
        if spans is not None:
            asked = sent["format"]["properties"]
            reply = _reply(json.dumps({k: v for k, v in spans.items() if k in asked}))
        body = json.dumps(reply).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


def _reply(content: str, done_reason: str = "stop") -> dict[str, Any]:
    return {
        "model": "granite4:micro",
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
    _Ollama.spans = None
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
    settings = LlmSettings(llm_provider="ollama", model_local="qwen3:8b")
    assert {settings.model_for(task) for task in Task} == {"qwen3:8b"}
    assert LlmSettings().llm_provider == "anthropic"
    assert LlmSettings().model_for(Task.EXTRACT) == "claude-sonnet-5-5"


def test_the_provider_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("RG_OLLAMA_URL", "http://ollama:11434")
    monkeypatch.setenv("RG_MODEL_LOCAL", "gemma4:e4b")
    settings = LlmSettings()
    assert settings.ollama_url == "http://ollama:11434"
    assert settings.model_for(Task.CLASSIFY) == "gemma4:e4b"


def test_the_request_carries_the_prompt_the_text_and_the_schema(
    tmp_path: Path, ollama: str
) -> None:
    classify(local_client(tmp_path, ollama, ollama_num_ctx=8192))
    assert _Ollama.paths == ["/api/chat"]
    sent = _Ollama.received[0]
    assert sent["model"] == "granite4:micro"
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
    assert usage.model == "ollama/granite4:micro"
    assert (usage.input_tokens, usage.output_tokens) == (812, 41)
    assert usage.cost_usd == 0
    assert usage.cached is False
    assert client.meter.records == [usage]


def test_a_local_recording_replays_with_the_server_stopped(tmp_path: Path, ollama: str) -> None:
    recorded = classify(local_client(tmp_path, ollama, mode="record"))
    replayed = classify(local_client(tmp_path, "http://127.0.0.1:9", mode="replay"))
    assert replayed.data == recorded.data
    assert replayed.usage.cached is True
    assert replayed.usage.model == "ollama/granite4:micro"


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
    _Ollama.reply = {"error": "model 'granite4:micro' not found"}
    client = local_client(tmp_path, ollama)
    with pytest.raises(ModelError, match="granite4:micro call failed"):
        classify(client)
    assert len(client.meter.records) == 1
    assert client.meter.records[0].cost_usd == 0


def test_no_server_is_a_model_error_and_nothing_else_is_tried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-not-used")
    client = local_client(tmp_path, "http://127.0.0.1:9", llm_timeout_s=2)
    with pytest.raises(ModelError, match="granite4:micro call failed"):
        classify(client)


def test_only_text_is_sent_to_the_local_model() -> None:
    transport = OllamaTransport("http://127.0.0.1:9", timeout_s=1, num_ctx=4096)
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": ""}}
    params: dict[str, Any] = {
        "model": "granite4:micro",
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


QUOTE = [
    "Quotation",
    "Quote no.: Q-7731",
    "Fabrication allowance (weeks): 30-36",
    "Time basis: working weeks",
    "Clock start: release to manufacture",
]


def _ingest_quote(client: ModelClient) -> Any:
    return ingest_documents(
        [InputFile("supplier.pdf", text_pdf(QUOTE))],
        project_id="ALPHA",
        package_id="UPS-1",
        as_of=datetime(2026, 12, 7, tzinfo=UTC),
        synthetic_data=True,
        llm_client=client,
    )


def test_a_local_model_reading_is_kept_only_when_the_page_prints_it(
    tmp_path: Path, ollama: str
) -> None:
    _Ollama.spans = {
        "lead_time": {"page": 1, "text": QUOTE[2]},
        "clock_basis": {"page": 1, "text": QUOTE[4]},
        "week_type": {"page": 1, "text": "Time basis: calendar weeks"},
    }
    ingested = _ingest_quote(local_client(tmp_path, ollama))
    (quote,) = ingested.result.records.quotes
    assert quote.lead_time_min_weeks is not None
    assert quote.lead_time_max_weeks is not None
    assert (quote.lead_time_min_weeks.value, quote.lead_time_max_weeks.value) == (30, 36)
    evidence = quote.lead_time_min_weeks.evidence
    assert evidence.method == "model_extracted"
    assert evidence.quote == QUOTE[2]
    assert evidence.page == 1
    assert evidence.bbox is not None
    assert read_pdf(text_pdf(QUOTE))[0].text().count(evidence.quote) == 1
    assert quote.clock_basis is not None
    assert quote.clock_basis.value == "from_release"
    # The page prints working weeks, so the unprinted line the model offered is dropped.
    assert quote.week_type is None
    usage = ingested.envelope.model_usage
    assert [u.model for u in usage] == ["ollama/granite4:micro"]
    assert usage[0].cost_usd == 0


def test_ingestion_is_unchanged_when_the_local_server_is_down(tmp_path: Path) -> None:
    ingested = _ingest_quote(local_client(tmp_path, "http://127.0.0.1:9", llm_timeout_s=2))
    (quote,) = ingested.result.records.quotes
    assert quote.quote_number is not None
    assert quote.lead_time_min_weeks is None
    assert quote.clock_basis is None
