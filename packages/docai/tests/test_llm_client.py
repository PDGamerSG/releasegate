"""The model client: routing, structured output, metering, and record and replay.

Every test uses a fake transport; none touches the network.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from anthropic.types import Message
from pydantic import BaseModel, Field

from releasegate_docai.llm.cassettes import CassetteStore, RawResponse
from releasegate_docai.llm.client import (
    AnthropicTransport,
    LlmMode,
    LlmSettings,
    ModelClient,
    Task,
    text_block,
)
from releasegate_docai.llm.errors import CassetteMissingError, ModelError
from releasegate_docai.llm.prices import TokenCounts
from releasegate_docai.llm.prompts import Prompt, parse_prompt

PROMPT = """---
id: classify
version: 3
task: classify
description: Decide which kind of project document a file is.
---
Classify the document.
"""


def prompt(text: str = PROMPT) -> Prompt:
    return parse_prompt(text.encode())


class Label(BaseModel):
    doc_type: str
    confidence: float = Field(ge=0, le=1)


class FakeTransport:
    def __init__(self, text: str = '{"doc_type": "po", "confidence": 0.9}', **kwargs: Any):
        self.text = text
        self.stop_reason: str | None = kwargs.get("stop_reason", "end_turn")
        self.sent: list[dict[str, Any]] = []

    def send(self, params: dict[str, Any]) -> RawResponse:
        self.sent.append(params)
        return RawResponse(
            model=params["model"],
            text=self.text,
            stop_reason=self.stop_reason,
            tokens=TokenCounts(input_tokens=1000, output_tokens=200, cache_read_tokens=500),
        )


class Clock:
    def __init__(self) -> None:
        self.now = 10.0

    def __call__(self) -> float:
        self.now += 0.25
        return self.now


def client(tmp_path: Path, mode: LlmMode, transport: FakeTransport | None = None) -> ModelClient:
    settings = LlmSettings(llm_mode=mode, cassette_dir=tmp_path / "cassettes")
    return ModelClient(settings, transport=transport, clock=Clock())


def classify(model_client: ModelClient) -> Any:
    return model_client.call(prompt(), content=[text_block("PURCHASE ORDER 4471")], output=Label)


def test_each_task_uses_its_configured_model() -> None:
    settings = LlmSettings(model_extract="claude-sonnet-test")
    assert settings.model_for(Task.CLASSIFY) == "claude-haiku-5-5"
    assert settings.model_for(Task.EXTRACT) == "claude-sonnet-test"
    assert settings.model_for(Task.ADJUDICATE) == "claude-opus-5-5"


def test_settings_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_LLM_MODE", "record")
    monkeypatch.setenv("RG_MODEL_CLASSIFY", "claude-haiku-test")
    monkeypatch.setenv("RG_LLM_TIMEOUT_S", "15")
    settings = LlmSettings()
    assert settings.llm_mode == "record"
    assert settings.model_for(Task.CLASSIFY) == "claude-haiku-test"
    assert settings.llm_timeout_s == 15


def test_the_request_asks_for_json_matching_the_output_model(tmp_path: Path) -> None:
    transport = FakeTransport()
    classify(client(tmp_path, "live", transport))
    params = transport.sent[0]
    assert params["model"] == "claude-haiku-5-5"
    assert params["system"] == "Classify the document."
    assert params["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "PURCHASE ORDER 4471"}]}
    ]
    schema = params["output_config"]["format"]["schema"]
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"doc_type", "confidence"}
    assert "temperature" not in params
    assert "tool_choice" not in params


def test_a_live_call_returns_typed_data_and_a_usage_record(tmp_path: Path) -> None:
    model_client = client(tmp_path, "live", FakeTransport())
    result = classify(model_client)
    assert result.data == Label(doc_type="po", confidence=0.9)
    usage = result.usage
    assert usage.model == "claude-haiku-5-5"
    assert usage.purpose == "classify"
    assert (usage.input_tokens, usage.output_tokens) == (1500, 200)
    # 1000 x 0.10 + 200 x 0.50 + 500 x 0.01 dollars per million tokens
    assert usage.cost_usd == pytest.approx(0.000205)
    assert usage.latency_ms == 250
    assert usage.cached is False
    assert (usage.prompt_id, usage.prompt_version) == ("classify", "3")
    assert usage.prompt_hash == prompt().sha256
    assert model_client.meter.records == [usage]


def test_record_then_replay_gives_the_same_answer_offline(tmp_path: Path) -> None:
    recorded = classify(client(tmp_path, "record", FakeTransport()))
    replaying = client(tmp_path, "replay")
    replayed = classify(replaying)
    assert replayed.data == recorded.data
    assert replayed.usage.cached is True
    assert replayed.usage.cost_usd == recorded.usage.cost_usd
    assert replayed.usage.latency_ms == recorded.usage.latency_ms
    assert replaying.meter.records == [replayed.usage]


def test_replay_never_calls_the_api(tmp_path: Path) -> None:
    transport = FakeTransport()
    with pytest.raises(CassetteMissingError, match="RG_LLM_MODE=record"):
        classify(client(tmp_path, "replay", transport))
    assert transport.sent == []


def test_a_changed_prompt_is_a_different_cassette(tmp_path: Path) -> None:
    classify(client(tmp_path, "record", FakeTransport()))
    replaying = client(tmp_path, "replay")
    with pytest.raises(CassetteMissingError):
        replaying.call(
            prompt(PROMPT.replace("the document.", "the document carefully.")),
            content=[text_block("PURCHASE ORDER 4471")],
            output=Label,
        )
    assert len(list(CassetteStore(tmp_path / "cassettes").root.rglob("*.json"))) == 1


@pytest.mark.parametrize(
    ("text", "stop_reason", "message"),
    [
        ('{"doc_type": "po", "confidence": 0.9}', "refusal", "declined"),
        ('{"doc_type": "po", "confid', "max_tokens", "cut off"),
        ('{"doc_type": "po", "confidence": 7}', "end_turn", "does not match Label"),
        ("The document is a purchase order.", "end_turn", "does not match Label"),
    ],
)
def test_an_unusable_reply_is_an_error_not_a_guess(
    tmp_path: Path, text: str, stop_reason: str, message: str
) -> None:
    model_client = client(tmp_path, "live", FakeTransport(text, stop_reason=stop_reason))
    with pytest.raises(ModelError, match=message):
        classify(model_client)
    assert len(model_client.meter.records) == 1, "a failed reply still costs money"


def test_a_recorded_failure_replays_as_the_same_failure(tmp_path: Path) -> None:
    with pytest.raises(ModelError, match="declined"):
        classify(client(tmp_path, "record", FakeTransport(stop_reason="refusal")))
    with pytest.raises(ModelError, match="declined"):
        classify(client(tmp_path, "replay"))


def test_a_model_without_a_price_is_refused(tmp_path: Path) -> None:
    settings = LlmSettings(llm_mode="live", model_classify="claude-unknown")
    model_client = ModelClient(settings, transport=FakeTransport(), clock=Clock())
    with pytest.raises(KeyError, match="no price for model claude-unknown"):
        classify(model_client)


def test_effort_is_sent_only_when_set(tmp_path: Path) -> None:
    model_client = client(tmp_path, "live", FakeTransport())
    plain = model_client.params(Task.EXTRACT, "s", [text_block("x")], Label)
    low = model_client.params(Task.EXTRACT, "s", [text_block("x")], Label, effort="low")
    assert "effort" not in plain["output_config"]
    assert low["output_config"]["effort"] == "low"
    assert plain["model"] == "claude-sonnet-5-5"


class FakeMessages:
    def __init__(self, reply: Message | Exception) -> None:
        self.reply = reply
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Message:
        self.kwargs = kwargs
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeSdk:
    def __init__(self, reply: Message | Exception) -> None:
        self.messages = FakeMessages(reply)


def sdk_transport(monkeypatch: pytest.MonkeyPatch, reply: Message | Exception) -> Any:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    transport = AnthropicTransport(timeout_s=5, max_retries=0)
    sdk = FakeSdk(reply)
    monkeypatch.setattr(transport, "_client", sdk)
    return transport, sdk


def test_the_sdk_transport_maps_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    message = Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": [{"type": "text", "text": '{"doc_type": "po", "confidence": 1}'}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {
                "input_tokens": 12,
                "output_tokens": 7,
                "cache_read_input_tokens": 3,
                "cache_creation_input_tokens": None,
            },
        }
    )
    transport, sdk = sdk_transport(monkeypatch, message)
    model_client = ModelClient(LlmSettings(llm_mode="live"), transport=transport)
    params = model_client.params(Task.CLASSIFY, "s", [text_block("x")], Label)
    response = transport.send(params)
    assert response.text == '{"doc_type": "po", "confidence": 1}'
    assert response.stop_reason == "end_turn"
    assert response.tokens == TokenCounts(input_tokens=12, output_tokens=7, cache_read_tokens=3)
    assert sdk.messages.kwargs["output_config"] == params["output_config"]
    assert sdk.messages.kwargs["stream"] is False


def test_an_api_failure_becomes_a_model_error(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    failure = anthropic.APIConnectionError(request=request)
    transport, _ = sdk_transport(monkeypatch, failure)
    model_client = ModelClient(LlmSettings(llm_mode="live"), transport=transport)
    with pytest.raises(ModelError, match="call failed: APIConnectionError"):
        classify(model_client)


def test_the_prompt_sets_model_tokens_and_effort_unless_overridden(tmp_path: Path) -> None:
    transport = FakeTransport()
    model_client = client(tmp_path, "live", transport)
    extract = prompt(
        PROMPT.replace("task: classify", "task: extract\neffort: medium\nmax_tokens: 2000")
    )
    model_client.call(extract, content=[text_block("x")], output=Label)
    model_client.call(
        extract, content=[text_block("x")], output=Label, max_tokens=500, effort="high"
    )
    first, second = transport.sent
    assert first["model"] == "claude-sonnet-5-5"
    assert (first["max_tokens"], first["output_config"]["effort"]) == (2000, "medium")
    assert (second["max_tokens"], second["output_config"]["effort"]) == (500, "high")
    assert first["system"] == "Classify the document."
