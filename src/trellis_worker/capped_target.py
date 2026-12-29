"""Protects a client's system: a daily cap, and a stop after repeated failures."""

from __future__ import annotations

import asyncio

from trellis_app.domain.errors import TargetDown
from trellis_app.domain.models import Target
from trellis_app.ports import WorkerStore
from trellis_core.domain.errors import DailyCapReached, TargetError
from trellis_core.domain.results import TargetRequest, TargetResponse
from trellis_core.ports.evaluation import Clock
from trellis_core.ports.evaluation import Target as EngineTarget

MAX_FAILURES = 5  # attempts in a row


class CappedTarget:
    """Counts every attempt before it is sent, as the cost guard does for models."""

    def __init__(
        self, inner: EngineTarget, target: Target, store: WorkerStore, clock: Clock
    ) -> None:
        self._inner = inner
        self._target = target
        self._store = store
        self._clock = clock
        self._failures = 0
        self._last = ""
        self._unavailable = False

    @property
    def name(self) -> str:
        """Target name."""
        return self._inner.name

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Send, unless the cap is used up or the system is down."""
        if self._failures >= MAX_FAILURES:
            raise TargetDown(
                f"{self.name} failed {MAX_FAILURES} times in a row: {self._last}",
                unavailable=self._unavailable,
            )
        now = self._clock.now()
        t = self._target
        free_at = self._store.count_request(t.workspace_id, t.id, now, t.daily_request_cap)
        if free_at is not None:
            wait = (free_at - now).total_seconds()
            raise DailyCapReached(self.name, wait, why=f"your limit of {t.daily_request_cap}")
        try:
            response = await self._inner.send(request)
        except TargetError as exc:
            self._failures += 1
            self._last = str(exc)
            self._unavailable = exc.unavailable
            raise
        except asyncio.CancelledError:  # timed out
            self._failures += 1
            self._last = "no reply in time"
            self._unavailable = True
            raise
        self._failures = 0
        return response
