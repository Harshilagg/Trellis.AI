"""RetryingTarget: adds timeouts and exponential-backoff retries to any Target."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest, TargetResponse
from trellis_core.ports.evaluation import Target

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]


class RetryingTarget:
    """Decorator around a Target: per-attempt timeout, retries only retryable errors."""

    def __init__(
        self,
        inner: Target,
        max_attempts: int = 3,
        timeout_s: float = 60.0,
        base_delay_s: float = 0.5,
        max_delay_s: float = 8.0,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._inner = inner
        self._max_attempts = max(1, max_attempts)
        self._timeout_s = timeout_s
        self._base_delay_s = base_delay_s
        self._max_delay_s = max_delay_s
        self._sleep = sleep

    @property
    def name(self) -> str:
        """Name of the wrapped target."""
        return self._inner.name

    def backoff(self, attempt: int) -> float:
        """Delay before retry number `attempt` (1-based): base * 2^(attempt-1), capped."""
        return min(self._max_delay_s, self._base_delay_s * 2 ** (attempt - 1))

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Try up to max_attempts times; re-raise the last error."""
        for attempt in range(1, self._max_attempts + 1):
            try:
                return await self._attempt(request)
            except TargetError as exc:
                if not exc.retryable or attempt == self._max_attempts:
                    raise
                delay = self.backoff(attempt)
                logger.info("retrying %s/%s in %.1fs: %s", self.name, request.case_id, delay, exc)
                await self._sleep(delay)
        raise AssertionError("unreachable")  # pragma: no cover

    async def _attempt(self, request: TargetRequest) -> TargetResponse:
        try:
            return await asyncio.wait_for(self._inner.send(request), timeout=self._timeout_s)
        except TimeoutError:
            raise TargetError(
                f"{self.name}: timed out after {self._timeout_s:.0f}s",
                retryable=True,
                unavailable=True,
            ) from None
