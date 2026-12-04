"""Model prices and the cost of one call.

Prices are US dollars per million tokens. The defaults are the published first-party API
rates for the models ReleaseGate uses; a JSON file named by ``RG_PRICE_TABLE`` replaces
them, so a price change needs no code change. A model missing from the table is an error,
because a call with an unknown cost would make the published cost figures wrong.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

MILLION = 1_000_000


class ModelPrice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input: Annotated[float, Field(ge=0)]
    output: Annotated[float, Field(ge=0)]
    cache_read: Annotated[float, Field(ge=0)]
    cache_write: Annotated[float, Field(ge=0)]
    """Five-minute cache writes, at 1.25 times the input price."""


DEFAULT_PRICES: dict[str, ModelPrice] = {
    "claude-haiku-5-5": ModelPrice(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
    "claude-sonnet-5-5": ModelPrice(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
    "claude-opus-5-5": ModelPrice(input=4.00, output=20.00, cache_read=0.20, cache_write=5.00),
}

_TABLE = TypeAdapter(dict[str, ModelPrice])


class TokenCounts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input_tokens: Annotated[int, Field(ge=0)] = 0
    output_tokens: Annotated[int, Field(ge=0)] = 0
    cache_read_tokens: Annotated[int, Field(ge=0)] = 0
    cache_write_tokens: Annotated[int, Field(ge=0)] = 0


class PriceTable:
    def __init__(self, prices: dict[str, ModelPrice] | None = None) -> None:
        self.prices = dict(DEFAULT_PRICES if prices is None else prices)

    @classmethod
    def from_file(cls, path: Path) -> PriceTable:
        return cls(_TABLE.validate_python(json.loads(path.read_text(encoding="utf-8"))))

    def cost_usd(self, model: str, tokens: TokenCounts) -> float:
        price = self.prices.get(model)
        if price is None:
            raise KeyError(f"no price for model {model}; add it to the price table")
        total = (
            tokens.input_tokens * price.input
            + tokens.output_tokens * price.output
            + tokens.cache_read_tokens * price.cache_read
            + tokens.cache_write_tokens * price.cache_write
        )
        return round(total / MILLION, 8)
