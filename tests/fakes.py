"""In-memory fakes of ports, for fast tests without files or network."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from trellis_evals.domain.models import GradeResult, TargetRequest, TargetResponse


class InMemoryCache:
    """Cache port backed by a dict."""

    def __init__(self) -> None:
        self.data: dict[str, GradeResult] = {}

    def get(self, key: str) -> GradeResult | None:
        return self.data.get(key)

    def put(self, key: str, value: GradeResult) -> None:
        self.data[key] = value


class ScriptedTarget:
    """Target that replies with a fixed sequence of texts (for judge tests)."""

    name = "scripted"

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.requests: list[TargetRequest] = []

    async def send(self, request: TargetRequest) -> TargetResponse:
        self.requests.append(request)
        return TargetResponse(text=self.replies.pop(0))


class FakeClock:
    """Clock that advances by a fixed step on every monotonic() call."""

    def __init__(self, step_s: float = 0.1) -> None:
        self._t = 0.0
        self._step = step_s
        self._start = datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self._start + timedelta(seconds=self._t)

    def monotonic(self) -> float:
        self._t += self._step
        return self._t
