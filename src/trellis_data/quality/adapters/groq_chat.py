"""OpenAI-compatible chat client (free tiers): short-429 retries, 5xx backoff, cap handling.

Daily caps, pacing and paid-tier stops are enforced by trellis_core's GuardedTransport,
which the container always passes in; this client adds per-call retries on top.

Nothing here logs request or response bodies, or the key; errors carry only the model name,
the HTTP status and the API's error code.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Sequence
from typing import Any

import httpx

from trellis_core.domain.cases import Message
from trellis_core.guard.llm_models import LLM
from trellis_data.domain.errors import DailyCapReached, ModelCallError

MAX_SHORT_WAIT_S = 90.0  # a 429 asking to wait longer than this is a daily cap
MAX_ATTEMPTS = 6
MIN_INTERVAL_S = 2.5  # stay well under the per-minute request limit
TIMEOUT_S = 120.0
_DURATION = re.compile(r"(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?$")


def parse_duration(value: str | None) -> float | None:
    """Seconds from a retry-after / x-ratelimit-reset value ('7.5', '14m24s', '862ms')."""
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        pass
    match = _DURATION.match(value.strip())
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds, millis = (float(g) if g else 0.0 for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def _error_code(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
    except ValueError:
        return ""
    return str(error.get("code") or error.get("type") or "")


def _mentions_daily(response: httpx.Response) -> bool:
    try:
        message = str(response.json().get("error", {}).get("message", ""))
    except ValueError:
        return False
    return "per day" in message.lower() or "(rpd)" in message.lower() or "(tpd)" in message.lower()


class OpenAICompatChat:
    """ChatModel for one model on an OpenAI-compatible provider."""

    def __init__(
        self,
        spec: LLM,
        base_url: str,
        api_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Any = asyncio.sleep,
        min_interval_s: float = MIN_INTERVAL_S,
    ) -> None:
        self._spec = spec
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._transport = transport
        self._sleep = sleep
        self._min_interval_s = min_interval_s
        self._last_call = 0.0
        self._capped = False
        self._capped_for: float | None = None
        self.calls = 0

    @property
    def name(self) -> str:
        """Short model name from config."""
        return self._spec.name

    def _payload(self, messages: Sequence[Message]) -> dict[str, Any]:
        return {
            "model": self._spec.model,
            "messages": [{"role": m.role.value, "content": m.content} for m in messages],
            **self._spec.params,
        }

    async def _pace(self) -> None:
        wait = self._last_call + self._min_interval_s - time.monotonic()
        if wait > 0:
            await self._sleep(wait)
        self._last_call = time.monotonic()

    async def complete(self, messages: Sequence[Message]) -> str:
        """Reply text. Raises DailyCapReached (stop this model) or ModelCallError (skip)."""
        if self._capped:
            raise DailyCapReached(self.name, self._capped_for)
        payload = self._payload(messages)
        last = ""
        async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=self._transport) as client:
            for attempt in range(1, MAX_ATTEMPTS + 1):
                await self._pace()
                try:
                    self.calls += 1
                    response = await client.post(self._url, headers=self._headers, json=payload)
                except httpx.TransportError as exc:
                    if attempt == MAX_ATTEMPTS:
                        raise ModelCallError(f"{self.name}: {type(exc).__name__}") from exc
                    await self._sleep(2.0**attempt)
                    continue
                last = f"HTTP {response.status_code} {_error_code(response)}".strip()
                if response.status_code == httpx.codes.OK:
                    return self._reply(response)
                if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                    wait = parse_duration(response.headers.get("retry-after")) or 2.0**attempt
                    if wait > MAX_SHORT_WAIT_S or _mentions_daily(response):
                        self._capped, self._capped_for = True, wait
                        raise DailyCapReached(self.name, wait)
                    await self._sleep(wait + 0.5)
                    continue
                if response.status_code >= httpx.codes.INTERNAL_SERVER_ERROR:
                    await self._sleep(2.0**attempt)
                    continue
                raise ModelCallError(
                    f"{self.name}: HTTP {response.status_code} {_error_code(response)}".strip()
                )
        raise ModelCallError(f"{self.name}: gave up after {MAX_ATTEMPTS} attempts (last: {last})")

    def _reply(self, response: httpx.Response) -> str:
        remaining = response.headers.get("x-ratelimit-remaining-requests")
        if remaining is not None and remaining.strip() == "0":
            # This answer is fine, but the next request would be refused.
            self._capped = True
            self._capped_for = parse_duration(response.headers.get("x-ratelimit-reset-requests"))
        try:
            text = response.json()["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError) as exc:
            raise ModelCallError(f"{self.name}: malformed response") from exc
        text = text.strip()
        if not text:
            raise ModelCallError(f"{self.name}: empty reply")
        return text


GroqChat = OpenAICompatChat  # backwards-compatible name
