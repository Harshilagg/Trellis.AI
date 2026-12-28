"""Cost guard for every LLM request Trellis makes (cross-check, ranking runs, judges).

`GuardedTransport` wraps httpx. For any POST to a configured provider it:
1. refuses models that are not in config/models.yaml or were not verified free;
2. refuses the request once the model's (or provider's) daily cap is used, counting every
   attempt in a rolling 24-hour window (stricter than any calendar-day reset);
3. paces requests per provider;
4. skips a model for the rest of the day after 3 errors in a row (ModelSkipped), so an outage
   can't use up the budget;
5. after the response: a billing / paid-tier / credits error stops the whole run
   (PaidTierError, never retried, no fallback); a daily-quota 429 stops that model
   (DailyCapReached).
Requests to other hosts (local targets, Hugging Face) pass through untouched.

Two keys for one service (groq, groq_2) are two providers with two separate budgets. A request
is charged to the provider whose key it actually carries, and no run ever moves to the other key.

`verify_free` runs before any chat request: the model must be listed by the provider's
/models endpoint and, for OpenRouter, every pricing field must be zero.

Logged: provider, model id and counts only. Never keys, prompts or answers.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from trellis_core.domain.errors import (
    DailyCapReached,
    ModelSkipped,
    PaidTierError,
    TrellisError,
    UnapprovedModelError,
)
from trellis_core.guard.llm_models import LLM, FreeCheck, ModelsFile

WINDOW = timedelta(hours=24)
MAX_SHORT_WAIT_S = 90.0
MAX_CONSECUTIVE_ERRORS = 3  # any mix of HTTP errors, timeouts and failed connections
PAID_PATTERN = re.compile(
    r"billing|paid tier|pay[- ]as[- ]you[- ]go|upgrade (your )?(plan|tier|account)|purchase|"
    r"payment required|insufficient (credits|balance|funds)|add credits|prepa(id|yment)|"
    r"spend(ing)? (cap|limit)",
    re.IGNORECASE,
)
DAILY_PATTERN = re.compile(r"per day|\bRPD\b|\bTPD\b|PerDay|daily", re.IGNORECASE)
SNIPPET_CHARS = 200
CHARS_PER_TOKEN = 3  # rough, on the safe side for English


class FreeCheckError(TrellisError):
    """A model could not be confirmed free (unlisted, priced, or /models unreachable)."""


# ---------------------------------------------------------------- ledger


@dataclass
class UsageLedger:
    """Append-only request log (JSONL) with rolling-window counts.

    The file is read again whenever it grew, so the worker and a CLI run see each other's
    requests and share one budget.
    """

    path: Path
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    _events: list[tuple[datetime, str, str]] = field(default_factory=list, init=False)

    _read_to: int = field(default=0, init=False)  # bytes of the file already counted

    def __post_init__(self) -> None:
        self._refresh()

    def _refresh(self) -> None:
        if not self.path.is_file() or self.path.stat().st_size <= self._read_to:
            return
        with self.path.open("rb") as handle:
            handle.seek(self._read_to)
            new = handle.read()
        new = new[: new.rfind(b"\n") + 1]  # another process may be writing the last line
        self._read_to += len(new)
        for line in new.decode("utf-8", "replace").splitlines():
            try:
                row = json.loads(line)
                ts = datetime.fromisoformat(row["ts"])
                self._events.append((ts, row["provider"], row["model"]))
            except (ValueError, KeyError):
                continue  # torn last line from a killed run

    def _recent(self) -> list[tuple[datetime, str, str]]:
        self._refresh()
        cutoff = self.now() - WINDOW
        return [e for e in self._events if e[0] > cutoff]

    def used_by_model(self, provider: str, model: str) -> int:
        """Requests to this model in the last 24 hours."""
        return sum(1 for _, p, m in self._recent() if p == provider and m == model)

    def used_by_provider(self, provider: str) -> int:
        """Requests to this provider in the last 24 hours."""
        return sum(1 for _, p, _ in self._recent() if p == provider)

    def free_at(self, provider: str, model: str | None, cap: int) -> datetime:
        """When the next request fits under the cap (now, if it already does)."""
        times = sorted(
            t for t, p, m in self._recent() if p == provider and (model is None or m == model)
        )
        return self.now() if len(times) < cap else times[len(times) - cap] + WINDOW

    def record(self, provider: str, model: str, run: str) -> None:
        """Count one request (written before it is sent, so a crash never under-counts)."""
        ts = self.now()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            row = {"ts": ts.isoformat(), "provider": provider, "model": model, "run": run}
            handle.write(json.dumps(row) + "\n")


# ---------------------------------------------------------------- breaker


class Breaker:
    """Skips a model for the rest of the (local) day after several errors in a row.

    Skips are kept in a file, so a second run on the same day doesn't try the model again.
    """

    def __init__(self, path: Path, now: Callable[[], datetime]) -> None:
        self._path = path
        self._now = now
        self._streak: Counter[tuple[str, str]] = Counter()
        self._skipped: dict[tuple[str, str], tuple[date, str]] = {}
        if path.is_file():
            for line in path.read_text("utf-8").splitlines():
                try:
                    row = json.loads(line)
                    day = date.fromisoformat(row["day"])
                    self._skipped[(row["provider"], row["model"])] = (day, row["why"])
                except (ValueError, KeyError):
                    continue  # torn last line from a killed run

    def _today(self) -> date:
        return self._now().astimezone().date()

    def skipped(self, provider: str, model: str) -> str | None:
        """Why the model is skipped today, or None if it may be used."""
        day, why = self._skipped.get((provider, model), (None, None))
        return why if day == self._today() else None

    def succeeded(self, provider: str, model: str) -> None:
        """A good response ends the streak."""
        self._streak[(provider, model)] = 0

    def failed(self, provider: str, model: str, error: str) -> str | None:
        """Count one error; return the reason if this one trips the breaker."""
        key = (provider, model)
        self._streak[key] += 1
        if self._streak[key] < MAX_CONSECUTIVE_ERRORS:
            return None
        self._streak[key] = 0
        why = f"{MAX_CONSECUTIVE_ERRORS} errors in a row, last: {error}"
        self._skipped[key] = (self._today(), why)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            row = {"day": str(self._today()), "provider": provider, "model": model, "why": why}
            handle.write(json.dumps(row) + "\n")
        return why


# ---------------------------------------------------------------- budget


@dataclass(frozen=True)
class Remaining:
    """What is left of one model's budget right now."""

    provider: str
    model: str
    used_24h: int
    cap: int | None
    provider_used_24h: int
    provider_cap: int | None

    @property
    def left(self) -> int | None:
        """Requests still allowed (None = no cap applies, which config forbids)."""
        lefts = []
        if self.cap is not None:
            lefts.append(self.cap - self.used_24h)
        if self.provider_cap is not None:
            lefts.append(self.provider_cap - self.provider_used_24h)
        return max(0, min(lefts)) if lefts else None


class Budget:
    """Daily caps from config/models.yaml, applied to the shared ledger."""

    def __init__(self, models: ModelsFile, ledger: UsageLedger, run: str) -> None:
        self.models = models
        self.ledger = ledger
        self.run = run
        self.breaker = Breaker(ledger.path.with_name("breaker.jsonl"), ledger.now)
        self.this_run: Counter[tuple[str, str]] = Counter()

    def _llm(self, provider: str, model_id: str) -> LLM | None:
        for llm in self.models.models:
            if llm.provider == provider and llm.model == model_id:
                return llm
        return None

    def display_name(self, provider: str, model_id: str) -> str:
        """The model's name in config/models.yaml, or provider/model id."""
        llm = self._llm(provider, model_id)
        return llm.name if llm else f"{provider}/{model_id}"

    def skipped_today(self) -> dict[str, str]:
        """{model name: why} for every configured model the breaker is skipping."""
        reasons = {m.name: self.breaker.skipped(m.provider, m.model) for m in self.models.models}
        return {name: why for name, why in reasons.items() if why}

    def remaining(self, llm: LLM) -> Remaining:
        """Current budget for one model."""
        provider = self.models.providers[llm.provider]
        return Remaining(
            provider=llm.provider,
            model=llm.model,
            used_24h=self.ledger.used_by_model(llm.provider, llm.model),
            cap=self.models.cap_for(llm),
            provider_used_24h=self.ledger.used_by_provider(llm.provider),
            provider_cap=provider.daily_cap_total,
        )

    def free_at(self, llm: LLM) -> datetime:
        """When this model may next be asked: caps, and the breaker's rest of the day."""
        when = self.ledger.now()
        cap, total = self.models.cap_for(llm), self.models.providers[llm.provider].daily_cap_total
        if cap is not None:
            when = max(when, self.ledger.free_at(llm.provider, llm.model, cap))
        if total is not None:
            when = max(when, self.ledger.free_at(llm.provider, None, total))
        if self.breaker.skipped(llm.provider, llm.model):
            local = self.ledger.now().astimezone()
            midnight = local.replace(hour=0, minute=1, second=0, microsecond=0)
            when = max(when, midnight + timedelta(days=1))
        return when

    def acquire(self, provider: str, model_id: str) -> None:
        """Count one request, or raise DailyCapReached if the budget is used up."""
        llm = self._llm(provider, model_id)
        if llm is None:
            raise UnapprovedModelError(f"{provider}/{model_id} is not in config/models.yaml")
        left = self.remaining(llm)
        if left.left is not None and left.left <= 0:
            raise DailyCapReached(llm.name, why="Trellis cap in config/models.yaml")
        self.ledger.record(provider, model_id, self.run)
        self.this_run[(provider, model_id)] += 1

    def run_log(self) -> dict[str, Any]:
        """Per-run audit record: provider, model id and request count."""
        return {
            "run": self.run,
            "ended": datetime.now(UTC).isoformat(),
            "requests": [
                {"provider": p, "model": m, "requests": n}
                for (p, m), n in sorted(self.this_run.items())
            ],
        }


def append_run_log(path: Path, budget: Budget) -> None:
    """Append the run's usage summary to the audit log (JSONL)."""
    if not budget.this_run:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(budget.run_log()) + "\n")


# ---------------------------------------------------------------- keys


def provider_keys(models: ModelsFile, env: Mapping[str, str]) -> dict[str, str]:
    """{provider: key} for every key that is set. Refuses one key behind two providers."""
    keys: dict[str, str] = {}
    for name, provider in models.providers.items():
        key = env.get(provider.api_key_env, "").strip()
        if not key:
            continue
        for other, seen in keys.items():
            if seen == key:
                raise FreeCheckError(
                    f"{provider.api_key_env} and {models.providers[other].api_key_env} hold the "
                    "same key: their budgets would be counted separately but spent together"
                )
        keys[name] = key
    return keys


def check_env_file(path: Path) -> None:
    """Refuse an env file that sets a name twice (only the last value would be used)."""
    if not path.is_file():
        return
    names = [
        line.split("=", 1)[0].strip().removeprefix("export ").strip()
        for line in path.read_text("utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    ]
    twice = sorted(name for name, n in Counter(names).items() if n > 1)
    if twice:
        raise FreeCheckError(f"{path} sets {', '.join(twice)} more than once; rename or remove one")


# ---------------------------------------------------------------- free verification


def _all_zero(pricing: Mapping[str, Any]) -> bool:
    try:
        return all(float(v) == 0 for v in pricing.values())
    except (TypeError, ValueError):
        return False


async def verify_free(
    models: ModelsFile,
    chosen: Sequence[LLM],
    env: Mapping[str, str],
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[tuple[str, str], str]:
    """Confirm each chosen model is free; return {(provider, model): evidence}. Raises if not."""
    evidence: dict[tuple[str, str], str] = {}
    by_provider: dict[str, list[LLM]] = {}
    for llm in chosen:
        by_provider.setdefault(llm.provider, []).append(llm)
    async with httpx.AsyncClient(timeout=60, transport=transport) as client:
        for name, llms in by_provider.items():
            provider = models.providers[name]
            key = env.get(provider.api_key_env, "")
            if not key:
                raise FreeCheckError(f"{name}: set {provider.api_key_env} in the environment")
            url = provider.base_url.rstrip("/") + "/models"
            try:
                response = await client.get(url, headers={"Authorization": f"Bearer {key}"})
            except httpx.HTTPError as exc:
                raise FreeCheckError(f"{name}: /models unreachable ({type(exc).__name__})") from exc
            if response.status_code != httpx.codes.OK:
                raise FreeCheckError(f"{name}: /models returned HTTP {response.status_code}")
            listed = {_model_id(m): m for m in response.json().get("data", [])}
            for llm in llms:
                entry = listed.get(llm.model)
                if entry is None:
                    raise FreeCheckError(f"{llm.name}: {llm.model} is not listed by {name}")
                if provider.free_check is FreeCheck.OPENROUTER_PRICING:
                    pricing = entry.get("pricing") or {}
                    if not pricing or not _all_zero(pricing):
                        raise FreeCheckError(
                            f"{llm.name}: {llm.model} is not $0 on {name} (pricing {pricing}); "
                            "refusing to run"
                        )
                    evidence[(name, llm.model)] = "pricing all 0: " + ", ".join(
                        f"{k}={v}" for k, v in sorted(pricing.items())
                    )
                else:
                    evidence[(name, llm.model)] = f"listed by {name} /models (free-tier key)"
    return evidence


def _model_id(entry: Mapping[str, Any]) -> str:
    raw = str(entry.get("id", ""))
    return raw.removeprefix("models/")  # Gemini lists "models/gemini-..."


# ---------------------------------------------------------------- transport


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def token_wait(headers: Mapping[str, str], body: Mapping[str, Any]) -> float:
    """Seconds until a request like this one fits the provider's tokens-per-minute limit.

    Groq counts the prompt plus the whole output allowance when a request arrives, and reports
    what is left on every reply. Returns 0 for providers that don't.
    """
    try:
        limit = float(headers["x-ratelimit-limit-tokens"])
        remaining = float(headers["x-ratelimit-remaining-tokens"])
    except (KeyError, ValueError):
        return 0.0
    allowance = body.get("max_completion_tokens") or body.get("max_tokens") or 0
    prompt = len(json.dumps(body.get("messages", []), ensure_ascii=False)) / CHARS_PER_TOKEN
    needed = min(limit, float(allowance) + prompt)
    if limit <= 0 or needed <= remaining:
        return 0.0
    return (needed - remaining) / (limit / 60)


class GuardedTransport(httpx.AsyncBaseTransport):
    """httpx transport enforcing the guard. Opens a fresh connection per request, so it works
    across separate event loops (the cross-check calls asyncio.run per request)."""

    def __init__(
        self,
        budget: Budget,
        verified: Mapping[tuple[str, str], str],
        inner: Callable[[], httpx.AsyncBaseTransport] = httpx.AsyncHTTPTransport,
        sleep: Callable[[float], Any] = asyncio.sleep,
        keys: Mapping[str, str] | None = None,
    ) -> None:
        """keys: {provider: key} from provider_keys(); needed when providers share a URL."""
        self._budget = budget
        self._verified = verified
        self._inner = inner
        self._sleep = sleep
        self._keys = dict(keys or {})
        self._next_slot: dict[str, float] = {}
        self._model_slot: dict[tuple[str, str], float] = {}

    def _provider_for(self, request: httpx.Request) -> str | None:
        """The provider this request spends from: matched by URL, then by the key it carries."""
        url = str(request.url)
        at_url = [
            name
            for name, provider in self._budget.models.providers.items()
            if url.startswith(provider.base_url.rstrip("/") + "/")
        ]
        if not at_url:
            return None
        if len(at_url) == 1 and at_url[0] not in self._keys:
            return at_url[0]
        sent = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        for name in at_url:
            if sent and self._keys.get(name) == sent:
                return name
        raise UnapprovedModelError(
            f"request to {' / '.join(at_url)} does not carry a configured key; refusing, because "
            "its usage could not be charged to the right budget"
        )

    async def _pace(self, provider: str, model_id: str) -> None:
        interval = self._budget.models.providers[provider].min_interval_s
        now = time.monotonic()
        tokens_free = self._model_slot.get((provider, model_id), 0.0)
        slot = max(now, self._next_slot.get(provider, 0.0), tokens_free)
        self._next_slot[provider] = slot + interval
        if slot > now:
            await self._sleep(slot - now)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Check, count, pace, send, inspect."""
        provider = self._provider_for(request)
        if provider is None or request.method != "POST":
            return await self._send(request)
        try:
            body = json.loads(request.content or b"{}")
        except ValueError:
            body = {}
        model_id = str(body.get("model", ""))
        if (provider, model_id) not in self._verified:
            raise UnapprovedModelError(
                f"{provider}/{model_id or '?'} was not verified free for this run; refusing"
            )
        self._refuse_skipped(provider, model_id)
        await self._pace(provider, model_id)
        self._refuse_skipped(provider, model_id)  # it may have tripped while this one waited
        self._budget.acquire(provider, model_id)
        try:
            response = await self._send(request)
        except (httpx.HTTPError, asyncio.CancelledError) as exc:  # cancelled = timed out
            self._budget.breaker.failed(provider, model_id, type(exc).__name__)
            raise
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            wait = _retry_after(response) or 0.0
            if wait <= MAX_SHORT_WAIT_S:
                # Hold this provider's next request until the provider says it's allowed.
                hold = time.monotonic() + max(wait, 5.0) + 0.5
                self._next_slot[provider] = max(self._next_slot.get(provider, 0.0), hold)
        if response.status_code >= httpx.codes.BAD_REQUEST:
            self._inspect_error(provider, model_id, response)
            why = self._budget.breaker.failed(provider, model_id, f"HTTP {response.status_code}")
            if why:
                raise ModelSkipped(self._budget.display_name(provider, model_id), why)
        else:
            self._budget.breaker.succeeded(provider, model_id)
            wait = token_wait(response.headers, body)
            self._model_slot[(provider, model_id)] = time.monotonic() + wait
        return response

    def _refuse_skipped(self, provider: str, model_id: str) -> None:
        why = self._budget.breaker.skipped(provider, model_id)
        if why:
            raise ModelSkipped(self._budget.display_name(provider, model_id), why)

    async def _send(self, request: httpx.Request) -> httpx.Response:
        transport = self._inner()
        try:
            response = await transport.handle_async_request(request)
            content = await response.aread()
        finally:
            await transport.aclose()
        # aread() already decoded the body: drop the encoding headers so httpx doesn't
        # decompress it a second time.
        headers = [
            (k, v)
            for k, v in response.headers.multi_items()
            if k.lower() not in {"content-encoding", "content-length", "transfer-encoding"}
        ]
        return httpx.Response(
            status_code=response.status_code,
            headers=headers,
            content=content,
            request=request,
            extensions={k: v for k, v in response.extensions.items() if k != "network_stream"},
        )

    def _inspect_error(self, provider: str, model_id: str, response: httpx.Response) -> None:
        text = response.text[:2000]
        name = f"{provider}/{model_id}"
        strict = self._budget.models.providers[provider].stop_on_billing_mention
        if response.status_code == httpx.codes.PAYMENT_REQUIRED or (
            strict and PAID_PATTERN.search(text)
        ):
            snippet = " ".join(text.split())[:SNIPPET_CHARS]
            raise PaidTierError(
                f"{name}: HTTP {response.status_code} mentions billing / paid tier; stopped "
                f"(no retry, no fallback). Provider said: {snippet}"
            )
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            wait = _retry_after(response)
            if DAILY_PATTERN.search(text) or (wait is not None and wait > MAX_SHORT_WAIT_S):
                llm = self._budget._llm(provider, model_id)
                raise DailyCapReached(llm.name if llm else name, wait, why="provider quota")


def load_models_file(path: Path) -> ModelsFile:
    """Read and validate config/models.yaml."""
    import yaml  # local: keeps importing trellis_core cheap
    from pydantic import ValidationError

    if not path.is_file():
        raise TrellisError(f"missing model config: {path}")
    try:
        return ModelsFile.model_validate(yaml.safe_load(path.read_text("utf-8")) or {})
    except ValidationError as exc:
        raise TrellisError(f"{path}: {exc}") from exc
