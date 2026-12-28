"""How long a run takes at the daily limits. Pure arithmetic."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from math import ceil
from typing import Literal

from trellis_app.domain.models import ModelInfo, RequestEstimate


def days_needed(requests: int, left_today: int, daily_limit: int) -> int:
    """1 = today is enough. Limits are counted over 24 hours, so this is approximate."""
    if requests <= left_today:
        return 1
    return 1 + ceil((requests - left_today) / daily_limit)


def for_models(
    planned: Sequence[tuple[ModelInfo, int, Literal["model", "judge"]]],
) -> list[RequestEstimate]:
    """One line per model. Models that share a provider's limit also wait for each other."""
    shared: Mapping[str, int] = defaultdict(int)
    for info, requests, _ in planned:
        shared[info.provider] += requests  # type: ignore[index]
    lines = []
    for info, requests, purpose in planned:
        days = days_needed(requests, info.left, info.limit)
        if info.provider_limit is not None:
            left = info.provider_left or 0
            days = max(days, days_needed(shared[info.provider], left, info.provider_limit))
        lines.append(
            RequestEstimate(
                name=info.name, key=info.key, purpose=purpose, requests=requests,
                left_today=info.left, daily_limit=info.limit, days=days,
            )
        )  # fmt: skip
    return lines


def in_words(answers: int, lines: Sequence[RequestEstimate]) -> str:
    """'120 answers: about 2 days at the daily limits (judge-x is the slowest).'"""
    slowest = max(lines, key=lambda line: line.days)
    if slowest.days == 1:
        return f"{answers} answers: fits in what is left of today's limits"
    return (
        f"{answers} answers: about {slowest.days} days at the daily limits "
        f"({slowest.name} allows {slowest.daily_limit} requests a day)"
    )
