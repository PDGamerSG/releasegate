"""A model served on the operator's own machine or network, through Ollama.

Some owners cannot send project documents to a public cloud. With
``RG_LLM_PROVIDER=ollama`` every model call goes to an open-weight model behind Ollama's
``/api/chat`` at ``RG_OLLAMA_URL``, and the Claude API is never contacted. The request is
the one the cloud provider gets: the registered prompt as the system message, the same
text, and the same JSON schema, which Ollama enforces while the model writes (``format``).
The reply is validated against the same Pydantic model, and the grounding guard checks
every proposed value against the page exactly as before, so a weaker model can lose
values but cannot add an unprinted one.

The transport uses only the standard library, so the private path adds no dependency.
It sends text only; a request with an image is refused rather than sent without it.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from releasegate_docai.llm.cassettes import RawResponse
from releasegate_docai.llm.errors import ModelError
from releasegate_docai.llm.prices import TokenCounts

MODEL_PREFIX = "ollama/"
"""Prefix of the model name in usage records, so a local run is told from a cloud run."""

_STOP_REASONS = {"stop": "end_turn", "length": "max_tokens"}


class OllamaTransport:
    def __init__(self, base_url: str, *, timeout_s: float, num_ctx: int) -> None:
        parts = urlsplit(base_url)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ValueError(f"RG_OLLAMA_URL must be an http or https address, not {base_url!r}")
        self._url = base_url.rstrip("/") + "/api/chat"
        self._timeout_s = timeout_s
        self._num_ctx = num_ctx

    def send(self, params: dict[str, Any]) -> RawResponse:
        model: str = params["model"]
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": params["system"]},
                *(_text_message(message) for message in params["messages"]),
            ],
            "format": params["output_config"]["format"]["schema"],
            "stream": False,
            # Thinking text would arrive outside the JSON and count against num_predict.
            "think": False,
            "options": {
                "temperature": 0,
                "num_ctx": self._num_ctx,
                "num_predict": params["max_tokens"],
            },
        }
        # The scheme was checked in __init__, so this can only open http or https.
        request = urllib.request.Request(
            self._url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as reply:
                answer = json.loads(reply.read())
            text = answer["message"]["content"]
            if not isinstance(text, str):
                raise TypeError("message.content is not text")
            tokens = TokenCounts(
                input_tokens=int(answer.get("prompt_eval_count") or 0),
                output_tokens=int(answer.get("eval_count") or 0),
            )
            done_reason = answer.get("done_reason")
        except (OSError, ValueError, KeyError, TypeError) as error:
            # urllib raises URLError and HTTPError (both OSError) and TimeoutError; a reply
            # that is not the documented JSON raises the rest. The reply is not logged.
            raise ModelError(f"{model} call failed: {type(error).__name__}") from error
        return RawResponse(
            model=MODEL_PREFIX + model,
            text=text,
            stop_reason=_STOP_REASONS.get(done_reason, done_reason),
            tokens=tokens,
        )


def _text_message(message: dict[str, Any]) -> dict[str, str]:
    content = message["content"]
    if isinstance(content, str):
        return {"role": message["role"], "content": content}
    parts: list[str] = []
    for block in content:
        if block.get("type") != "text":
            raise ModelError("the local provider reads text only; this request has another block")
        parts.append(block["text"])
    return {"role": message["role"], "content": "\n\n".join(parts)}
