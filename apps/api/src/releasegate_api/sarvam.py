"""A small client for Sarvam's text translation API (``POST /translate``).

Only hand-off wording goes through it: why a person must act, the evidence that would
settle it, and the draft question. Quotes from documents are never sent, so a citation
always shows the words of its source.

The client never logs the text it sends or receives, only status codes. Answers are
cached in memory by model, language and text, so the same hand-off is paid for once
per process.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

log = logging.getLogger("releasegate_api.sarvam")

SarvamModel = Literal["mayura:v1", "sarvam-translate:v1"]

MAX_INPUT = 1000
"""Longest input ``mayura:v1`` accepts, in characters."""

CACHE_SIZE = 512


class TranslationUnavailableError(Exception):
    """Sarvam did not answer, or refused for quota or rate limits. Worth retrying later."""


class TranslationRefusedError(Exception):
    """Sarvam answered with an error that a retry will not fix, such as a bad key."""


class _Answer(BaseModel):
    translated_text: str
    request_id: str | None = None


@dataclass(frozen=True, slots=True)
class Translation:
    text: str
    request_id: str | None


class SarvamClient:
    """Translates English text into one Indian language with ``POST /translate``."""

    def __init__(
        self,
        api_key: str,
        *,
        model: SarvamModel = "mayura:v1",
        base_url: str = "https://api.sarvam.ai",
        timeout_s: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model: SarvamModel = model
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout_s,
            headers={"api-subscription-key": api_key},
            transport=transport,
        )
        self._cache: OrderedDict[tuple[str, str, str], Translation] = OrderedDict()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def translate(self, text: str, target: str) -> Translation:
        """``text`` (English) in ``target`` language, with digits kept as 0-9."""
        if len(text) > MAX_INPUT:
            raise ValueError(f"text is longer than {MAX_INPUT} characters")
        key = (self.model, target, text)
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        body = {
            "input": text,
            "source_language_code": "en-IN",
            "target_language_code": target,
            "model": self.model,
            "mode": "formal",
            "numerals_format": "international",
        }
        try:
            response = await self._client.post("/translate", json=body)
        except httpx.HTTPError as error:
            log.warning("sarvam translate failed: %s", type(error).__name__)
            raise TranslationUnavailableError("Sarvam did not answer.") from error
        if response.status_code == 429 or response.status_code >= 500:
            log.warning("sarvam translate answered %s", response.status_code)
            raise TranslationUnavailableError(f"Sarvam answered {response.status_code}.")
        if response.status_code != 200:
            log.warning("sarvam translate answered %s", response.status_code)
            raise TranslationRefusedError(f"Sarvam refused the request ({response.status_code}).")
        try:
            answer = _Answer.model_validate_json(response.content)
        except ValidationError as error:
            raise TranslationRefusedError("Sarvam answered in an unexpected shape.") from error
        translation = Translation(answer.translated_text, answer.request_id)
        self._cache[key] = translation
        if len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return translation
