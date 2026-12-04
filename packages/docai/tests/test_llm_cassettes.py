from __future__ import annotations

from pathlib import Path

import pytest

from releasegate_docai.llm.cassettes import (
    Cassette,
    CassetteMissingError,
    CassetteStore,
    RawResponse,
    request_key,
)
from releasegate_docai.llm.prices import TokenCounts


def test_the_key_ignores_dict_order_but_not_content() -> None:
    first = request_key({"model": "m", "messages": [{"role": "user", "content": "x"}]})
    second = request_key({"messages": [{"content": "x", "role": "user"}], "model": "m"})
    assert first == second
    assert first != request_key({"model": "m", "messages": [{"role": "user", "content": "y"}]})


def test_a_saved_cassette_loads_back(tmp_path: Path) -> None:
    store = CassetteStore(tmp_path)
    key = request_key({"a": 1})
    cassette = Cassette(
        key=key,
        purpose="classify",
        response=RawResponse(
            model="claude-haiku-5-5",
            text='{"doc_type": "quote"}',
            stop_reason="end_turn",
            tokens=TokenCounts(input_tokens=10, output_tokens=3),
        ),
        latency_ms=420,
    )
    path = store.save(cassette)
    assert path == tmp_path / key[:2] / f"{key}.json"
    assert store.load(key) == cassette
    assert '"schema": "releasegate-cassette/1"' in path.read_text(encoding="utf-8")


def test_a_missing_recording_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(CassetteMissingError, match="RG_LLM_MODE=record"):
        CassetteStore(tmp_path).load(request_key({"b": 2}))
