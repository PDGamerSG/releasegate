from __future__ import annotations

import json
from pathlib import Path

import pytest

from releasegate_docai.llm.prices import DEFAULT_PRICES, PriceTable, TokenCounts


def test_cost_adds_every_token_kind_at_its_rate() -> None:
    tokens = TokenCounts(
        input_tokens=1_000_000, output_tokens=200_000, cache_read_tokens=500_000,
        cache_write_tokens=100_000,
    )  # fmt: skip
    # 2.00 + 0.2 * 10.00 + 0.5 * 0.10 + 0.1 * 2.50
    assert PriceTable().cost_usd("claude-sonnet-5-5", tokens) == pytest.approx(4.30)


def test_the_default_table_covers_the_three_routed_models() -> None:
    assert set(DEFAULT_PRICES) == {"claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"}
    one = TokenCounts(input_tokens=1_000_000)
    costs = [PriceTable().cost_usd(m, one) for m in ("claude-haiku-5-5", "claude-opus-5-5")]
    assert costs == [pytest.approx(0.10), pytest.approx(4.00)]


def test_an_unknown_model_has_no_price() -> None:
    with pytest.raises(KeyError, match="no price for model claude-x"):
        PriceTable().cost_usd("claude-x", TokenCounts())


def test_a_price_file_replaces_the_defaults(tmp_path: Path) -> None:
    path = tmp_path / "prices.json"
    path.write_text(
        json.dumps({"m": {"input": 1, "output": 2, "cache_read": 0, "cache_write": 0}}),
        encoding="utf-8",
    )
    table = PriceTable.from_file(path)
    assert set(table.prices) == {"m"}
    assert table.cost_usd("m", TokenCounts(input_tokens=500_000, output_tokens=500_000)) == 1.5
