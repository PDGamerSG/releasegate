"""The one way ReleaseGate calls a language model.

Every call goes through :class:`ModelClient`, which

- picks the model for the task (classify with Haiku, extract with Sonnet, settle conflicts
  with Opus), from settings so a model change needs no code change;
- asks for structured output with a JSON schema (``output_config.format``) and validates
  the reply against the same Pydantic model, so callers get typed data or an error, never
  free text;
- sets a timeout and lets the SDK retry rate limits and server errors with backoff;
- meters tokens, cost and latency into a :class:`~releasegate_core.envelope.ModelUsage`
  record for every call; and
- records and replays responses (:mod:`releasegate_docai.llm.cassettes`), so tests and
  evaluation runs need no network and no API key; and
- sends the same request to an open-weight model served locally when
  ``RG_LLM_PROVIDER=ollama`` (:mod:`releasegate_docai.llm.local`), so a private deployment
  never contacts the Claude API.

Structured output uses ``output_config.format`` rather than a forced tool call: the
current Sonnet and Opus models reject a forced ``tool_choice``, and the JSON-schema format
gives the same guarantee of one parseable JSON object. No temperature is sent; the models
reject it. A refusal, a reply cut off at ``max_tokens``, or a reply that fails validation
raises :class:`~releasegate_docai.llm.errors.ModelError`, and the caller turns that into an
``unresolved`` value, never a guess (AGENTS.md §2).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

import anthropic
from anthropic.types import Message
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from releasegate_core.envelope import ModelUsage
from releasegate_docai.llm.cassettes import Cassette, CassetteStore, RawResponse, request_key
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.local import OllamaTransport
from releasegate_docai.llm.prices import PriceTable, TokenCounts

if TYPE_CHECKING:
    from releasegate_docai.llm.prompts import Prompt

LlmMode = Literal["live", "replay", "record"]
LlmProvider = Literal["anthropic", "ollama"]
Effort = Literal["low", "medium", "high"]
DEFAULT_MAX_TOKENS = 8192
"""Below the size at which the SDK insists on streaming."""


class Task(StrEnum):
    CLASSIFY = "classify"
    EXTRACT = "extract"
    ADJUDICATE = "adjudicate"


class LlmSettings(BaseSettings):
    """Model settings from ``RG_*`` environment variables (see ``.env.example``)."""

    model_config = SettingsConfigDict(env_prefix="RG_", extra="ignore", protected_namespaces=())

    llm_mode: LlmMode = "replay"
    llm_provider: LlmProvider = "anthropic"
    model_classify: str = "claude-haiku-5-5"
    model_extract: str = "claude-sonnet-5-5"
    model_adjudicate: str = "claude-opus-5-5"
    model_local: str = "granite4:micro"
    """The Ollama model tag that serves every task when the provider is ``ollama``."""
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_num_ctx: int = Field(default=16384, ge=2048)
    """Context window asked of the local model; a long document must fit with the reply."""
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 3
    cassette_dir: Path = Path("packages/docai/cassettes")
    price_table: Path | None = None

    def model_for(self, task: Task) -> str:
        if self.llm_provider == "ollama":
            return self.model_local
        return {
            Task.CLASSIFY: self.model_classify,
            Task.EXTRACT: self.model_extract,
            Task.ADJUDICATE: self.model_adjudicate,
        }[task]


class ModelResult[T: BaseModel](BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    data: T
    usage: ModelUsage


class Transport(Protocol):
    """Sends one request to the API. Tests use a fake; production uses the SDK."""

    def send(self, params: dict[str, Any]) -> RawResponse: ...


class AnthropicTransport:
    def __init__(self, timeout_s: float, max_retries: int) -> None:
        # The SDK reads ANTHROPIC_API_KEY from the environment and retries 408, 409, 429
        # and 5xx responses with exponential backoff.
        self._client = anthropic.Anthropic(timeout=timeout_s, max_retries=max_retries)

    def send(self, params: dict[str, Any]) -> RawResponse:
        try:
            message: Message = self._client.messages.create(
                model=params["model"],
                max_tokens=params["max_tokens"],
                system=params["system"],
                messages=params["messages"],
                output_config=params["output_config"],
                stream=False,
            )
        except (anthropic.APIError, TypeError) as error:
            # The SDK reports missing authentication as TypeError before sending.
            raise ModelError(f"{params['model']} call failed: {type(error).__name__}") from error
        text = next((block.text for block in message.content if block.type == "text"), "")
        usage = message.usage
        return RawResponse(
            model=message.model,
            text=text,
            stop_reason=message.stop_reason,
            tokens=TokenCounts(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_input_tokens or 0,
                cache_write_tokens=usage.cache_creation_input_tokens or 0,
            ),
        )


class UsageMeter:
    """Collects the usage record of every call, for the envelope and the run metrics."""

    def __init__(self) -> None:
        self.records: list[ModelUsage] = []

    def add(self, usage: ModelUsage) -> None:
        self.records.append(usage)

    @property
    def cost_usd(self) -> float:
        return round(sum(r.cost_usd for r in self.records), 8)

    @property
    def latency_ms(self) -> int:
        return sum(r.latency_ms for r in self.records)


def text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def output_schema(output: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema sent for ``output``, in the subset structured output accepts.

    Constraints the API does not enforce (lengths, ranges, patterns) move into the field
    descriptions; Pydantic still enforces them when the reply is validated.
    """
    return anthropic.transform_schema(output)


class ModelClient:
    def __init__(
        self,
        settings: LlmSettings | None = None,
        *,
        transport: Transport | None = None,
        store: CassetteStore | None = None,
        prices: PriceTable | None = None,
        meter: UsageMeter | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.settings = settings or LlmSettings()
        self.mode: LlmMode = self.settings.llm_mode
        self.store = store or CassetteStore(self.settings.cassette_dir)
        if prices is None and self.settings.price_table is not None:
            prices = PriceTable.from_file(self.settings.price_table)
        self.prices = prices or PriceTable()
        self.meter = meter or UsageMeter()
        self._transport = transport
        self._clock = clock

    def _live(self) -> Transport:
        if self._transport is None:
            settings = self.settings
            if settings.llm_provider == "ollama":
                self._transport = OllamaTransport(
                    settings.ollama_url,
                    timeout_s=settings.llm_timeout_s,
                    num_ctx=settings.ollama_num_ctx,
                )
            else:
                self._transport = AnthropicTransport(
                    settings.llm_timeout_s, settings.llm_max_retries
                )
        return self._transport

    def _cost_usd(self, model: str, response: RawResponse) -> float:
        """API spend of one call. A model on the operator's own hardware has none."""
        if self.settings.llm_provider == "ollama":
            return 0.0
        return self.prices.cost_usd(model, response.tokens)

    def params(
        self,
        task: Task,
        system: str,
        content: list[dict[str, Any]],
        output: type[BaseModel],
        max_tokens: int = DEFAULT_MAX_TOKENS,
        effort: Effort | None = None,
    ) -> dict[str, Any]:
        """The exact request body. Its hash names the cassette."""
        config: dict[str, Any] = {
            "format": {"type": "json_schema", "schema": output_schema(output)}
        }
        if effort is not None:
            config["effort"] = effort
        return {
            "model": self.settings.model_for(task),
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": content}],
            "output_config": config,
        }

    def call[T: BaseModel](
        self,
        prompt: Prompt,
        *,
        content: list[dict[str, Any]],
        output: type[T],
        purpose: str | None = None,
        max_tokens: int | None = None,
        effort: Effort | None = None,
    ) -> ModelResult[T]:
        """One structured call with a registered prompt as the system prompt.

        The prompt picks the task, and so the model, and supplies default ``max_tokens``
        and ``effort``. Its id, version and hash go into the usage record. Raises
        :class:`ModelError` instead of returning a guess.
        """
        purpose = purpose or prompt.id
        params = self._prompt_params(prompt, content, output, max_tokens, effort)
        key = request_key(params)
        if self.mode == "replay":
            cassette = self.store.load(key)
            response, latency_ms, cached = cassette.response, cassette.latency_ms, True
        else:
            started = self._clock()
            try:
                response = self._live().send(params)
            except (ModelError, OSError):
                self.meter.add(
                    ModelUsage(
                        model=self.settings.model_for(prompt.meta.task),
                        purpose=purpose,
                        input_tokens=0,
                        output_tokens=0,
                        cost_usd=0.0,
                        latency_ms=max(0, round((self._clock() - started) * 1000)),
                        prompt_id=prompt.id,
                        prompt_version=str(prompt.version),
                        prompt_hash=prompt.sha256,
                    )
                )
                raise
            latency_ms = max(0, round((self._clock() - started) * 1000))
            cached = False
            if self.mode == "record":
                self.store.save(
                    Cassette(key=key, purpose=purpose, response=response, latency_ms=latency_ms)
                )
        usage = ModelUsage(
            model=response.model,
            purpose=purpose,
            input_tokens=_all_input(response.tokens),
            output_tokens=response.tokens.output_tokens,
            cost_usd=self._cost_usd(params["model"], response),
            latency_ms=latency_ms,
            cached=cached,
            prompt_id=prompt.id,
            prompt_version=str(prompt.version),
            prompt_hash=prompt.sha256,
        )
        self.meter.add(usage)
        return ModelResult[output](data=_parse(response, output), usage=usage)

    def has_cassette(
        self, prompt: Prompt, content: list[dict[str, Any]], output: type[BaseModel]
    ) -> bool:
        """Whether a call using the prompt's default settings has an exact recording."""
        return self.store.path_for(
            request_key(self._prompt_params(prompt, content, output))
        ).is_file()

    def _prompt_params(
        self,
        prompt: Prompt,
        content: list[dict[str, Any]],
        output: type[BaseModel],
        max_tokens: int | None = None,
        effort: Effort | None = None,
    ) -> dict[str, Any]:
        meta = prompt.meta
        return self.params(
            meta.task,
            prompt.text,
            content,
            output,
            max_tokens or meta.max_tokens or DEFAULT_MAX_TOKENS,
            effort or meta.effort,
        )


def _all_input(tokens: TokenCounts) -> int:
    """Uncached, cache-read and cache-write input tokens together."""
    return tokens.input_tokens + tokens.cache_read_tokens + tokens.cache_write_tokens


def _parse[T: BaseModel](response: RawResponse, output: type[T]) -> T:
    if response.stop_reason == "refusal":
        raise ModelError(f"{response.model} declined the request")
    if response.stop_reason == "max_tokens":
        raise ModelError(f"{response.model} reply was cut off at max_tokens")
    try:
        return output.model_validate_json(response.text)
    except ValidationError as error:
        raise ModelError(
            f"{response.model} reply does not match {output.__name__}: {error.error_count()} errors"
        ) from error
