"""Token counting and cost estimation adapters (kept separate from Target, per ISP)."""

from __future__ import annotations

import math
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from trellis_evals.domain.models import TokenUsage


class Price(BaseModel):
    """USD price per one million tokens."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    input_per_1m: float = Field(ge=0)
    output_per_1m: float = Field(ge=0)


class PriceTableCostEstimator:
    """Looks up a per-target price from config and multiplies by token usage."""

    def __init__(self, prices: Mapping[str, Price]) -> None:
        self._prices = dict(prices)

    def estimate(self, target_name: str, usage: TokenUsage) -> float | None:
        """Return USD cost, or None if the target has no configured price."""
        price = self._prices.get(target_name)
        if price is None:
            return None
        return (
            usage.input_tokens * price.input_per_1m + usage.output_tokens * price.output_per_1m
        ) / 1_000_000


class ApproxTokenCounter:
    """Rough token estimate (~4 characters per token) for targets that report no usage."""

    def __init__(self, chars_per_token: float = 4.0) -> None:
        self._chars_per_token = chars_per_token

    def count(self, text: str) -> int:
        """Return ceil(len(text) / chars_per_token)."""
        return math.ceil(len(text) / self._chars_per_token) if text else 0
