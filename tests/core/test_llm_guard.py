"""The cost guard: config rules, rolling caps, unapproved models, paid-tier stops."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from trellis_core.domain.errors import (
    DailyCapReached,
    ModelSkipped,
    PaidTierError,
    UnapprovedModelError,
)
from trellis_core.guard.llm_guard import (
    Breaker,
    Budget,
    FreeCheckError,
    GuardedTransport,
    UsageLedger,
    check_env_file,
    load_models_file,
    provider_keys,
    token_wait,
    verify_free,
)
from trellis_core.guard.llm_models import LLMRole, ModelsFile, Provider

PROVIDERS: dict[str, Any] = {
    "groq": {
        "base_url": "https://groq.test/v1",
        "api_key_env": "G",
        "free_check": "listed",
        "daily_cap_per_model": 2,
        "min_interval_s": 0,
        "stop_on_billing_mention": False,
    },
    "or": {
        "base_url": "https://or.test/v1",
        "api_key_env": "O",
        "free_check": "openrouter_pricing",
        "daily_cap_total": 3,
        "min_interval_s": 0,
        "model_pattern": ":free$",
    },
}


def m(name: str, provider: str, model: str, roles: list[str], maker: str = "") -> dict[str, Any]:
    return {
        "name": name,
        "maker": maker or name,
        "provider": provider,
        "model": model,
        "roles": roles,
    }


def models_file(*extra: dict[str, Any]) -> ModelsFile:
    return ModelsFile.model_validate(
        {
            "providers": PROVIDERS,
            "models": [
                m("r1", "groq", "a", ["ranked"], "Acme"),
                m("r2", "or", "b:free", ["ranked"]),
                m("j", "or", "c:free", ["judge"], "Judgeco"),
                *extra,
            ],
        }
    )


def test_config_rules() -> None:
    models_file()
    with pytest.raises(ValidationError, match="must match"):
        models_file(m("x", "or", "paid-model", ["ranked"]))
    with pytest.raises(ValidationError, match="different maker"):
        models_file(m("x", "groq", "z", ["ranked"], "Judgeco"))
    cross = [m(f"c{i}", "groq", f"c{i}", ["cross_check"]) for i in range(3)]
    judge = m("cj", "groq", "cj", ["cross_check_judge"])
    models_file(*cross, judge)
    with pytest.raises(ValidationError, match="must not be cross_check"):
        models_file(*cross, judge, m("x", "groq", "c0", ["ranked"], "Other"))
    with pytest.raises(ValidationError, match="daily_cap"):
        models_file({**m("x", "groq", "q", ["ranked"], "Q"), "daily_cap": 99})


def test_ledger_window_is_rolling(tmp_path: Path) -> None:
    clock = [datetime(2026, 12, 24, 12, tzinfo=UTC)]
    ledger = UsageLedger(tmp_path / "l.jsonl", now=lambda: clock[0])
    ledger.record("groq", "a", "run")
    clock[0] += timedelta(hours=23)
    ledger.record("groq", "a", "run")
    assert ledger.used_by_model("groq", "a") == 2
    clock[0] += timedelta(hours=2)
    assert ledger.used_by_model("groq", "a") == 1
    reloaded = UsageLedger(tmp_path / "l.jsonl", now=lambda: clock[0])
    assert reloaded.used_by_provider("groq") == 1


def guarded(tmp_path: Path, handler: Any) -> tuple[httpx.AsyncClient, Budget, list[str]]:
    sent: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(str(request.url))
        return handler(request)

    budget = Budget(models_file(), UsageLedger(tmp_path / "l.jsonl"), "test")
    verified = {("groq", "a"): "ok", ("or", "b:free"): "ok", ("or", "c:free"): "ok"}

    async def no_wait(seconds: float) -> None:
        """Pacing is computed but not slept, so tests stay fast."""

    transport = GuardedTransport(
        budget, verified, inner=lambda: httpx.MockTransport(record), sleep=no_wait
    )
    return httpx.AsyncClient(transport=transport), budget, sent


def post(client: httpx.AsyncClient, base: str, model: str) -> httpx.Response:
    async def go() -> httpx.Response:
        return await client.post(f"{base}/chat/completions", json={"model": model})

    return asyncio.run(go())


def test_caps_are_enforced_before_sending(tmp_path: Path) -> None:
    client, budget, sent = guarded(tmp_path, lambda r: httpx.Response(200, json={}))
    post(client, "https://groq.test/v1", "a")
    post(client, "https://groq.test/v1", "a")
    with pytest.raises(DailyCapReached):
        post(client, "https://groq.test/v1", "a")
    assert len(sent) == 2  # the third request never left the machine
    for model in ("b:free", "c:free", "b:free"):
        post(client, "https://or.test/v1", model)
    with pytest.raises(DailyCapReached):  # provider total 3
        post(client, "https://or.test/v1", "c:free")
    assert budget.run_log()["requests"] == [
        {"provider": "groq", "model": "a", "requests": 2},
        {"provider": "or", "model": "b:free", "requests": 2},
        {"provider": "or", "model": "c:free", "requests": 1},
    ]


def test_unapproved_model_is_refused(tmp_path: Path) -> None:
    client, _, sent = guarded(tmp_path, lambda r: httpx.Response(200, json={}))
    with pytest.raises(UnapprovedModelError):
        post(client, "https://or.test/v1", "expensive/model")
    assert sent == []
    asyncio.run(client.get("https://huggingface.co/x"))  # other hosts pass through
    assert sent == ["https://huggingface.co/x"]


def test_billing_errors_stop_the_run(tmp_path: Path) -> None:
    body = {"error": {"message": "Add credits to continue; check your billing details"}}
    client, _, _ = guarded(tmp_path, lambda r: httpx.Response(400, json=body))
    with pytest.raises(PaidTierError):
        post(client, "https://or.test/v1", "b:free")
    client, _, _ = guarded(tmp_path, lambda r: httpx.Response(402, json={}))
    with pytest.raises(PaidTierError):
        post(client, "https://groq.test/v1", "a")


def test_groq_upsell_429_is_only_a_short_wait(tmp_path: Path) -> None:
    body = {"error": {"message": "Rate limit on tokens per minute. Upgrade at /settings/billing"}}
    client, _, _ = guarded(
        tmp_path, lambda r: httpx.Response(429, json=body, headers={"retry-after": "3"})
    )
    assert post(client, "https://groq.test/v1", "a").status_code == 429


def test_provider_daily_quota_stops_the_model(tmp_path: Path) -> None:
    body = {"error": {"message": "Rate limit reached on requests per day (RPD)"}}
    client, _, _ = guarded(tmp_path, lambda r: httpx.Response(429, json=body))
    with pytest.raises(DailyCapReached):
        post(client, "https://groq.test/v1", "a")


def test_verify_free_checks_openrouter_pricing() -> None:
    def listing(pricing: dict[str, str]) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            data = [
                {"id": "b:free", "pricing": pricing},
                {"id": "a"},
                {"id": "c:free", "pricing": {"prompt": "0", "completion": "0"}},
            ]
            return httpx.Response(200, content=json.dumps({"data": data}))

        return httpx.MockTransport(handler)

    file = models_file()
    chosen = [file.get("r1"), file.get("r2")]
    env = {"G": "k", "O": "k"}
    ok = asyncio.run(verify_free(file, chosen, env, listing({"prompt": "0", "completion": "0"})))
    assert "pricing all 0" in ok[("or", "b:free")]
    with pytest.raises(FreeCheckError, match="not \\$0"):
        asyncio.run(
            verify_free(file, chosen, env, listing({"prompt": "0.0001", "completion": "0"}))
        )
    with pytest.raises(FreeCheckError, match="set O"):
        asyncio.run(verify_free(file, chosen, {"G": "k"}, listing({})))


def test_gzip_body_is_decoded_once(tmp_path: Path) -> None:
    import gzip

    body = gzip.compress(json.dumps({"ok": True}).encode())
    client, _, _ = guarded(
        tmp_path, lambda r: httpx.Response(200, content=body, headers={"content-encoding": "gzip"})
    )
    assert post(client, "https://groq.test/v1", "a").json() == {"ok": True}


def test_repeated_429s_stop_the_model(tmp_path: Path) -> None:
    body = {"error": {"message": "temporarily rate-limited upstream"}}
    client, _, sent = guarded(
        tmp_path, lambda r: httpx.Response(429, json=body, headers={"retry-after": "2"})
    )
    for _ in range(2):
        assert post(client, "https://or.test/v1", "b:free").status_code == 429
    with pytest.raises(DailyCapReached, match="in a row"):
        post(client, "https://or.test/v1", "b:free")
    assert len(sent) == 3


# ---------------------------------------------------------------- two keys, two budgets


def two_keys(tmp_path: Path) -> tuple[Any, Budget, list[str]]:
    file = ModelsFile.model_validate(
        {
            "providers": {**PROVIDERS, "groq_2": {**PROVIDERS["groq"], "api_key_env": "G2"}},
            "models": [
                m("one", "groq", "a", ["ranked"], "Acme"),
                m("two", "groq_2", "a", ["agent"], "Acme"),
            ],
        }
    )
    budget = Budget(file, UsageLedger(tmp_path / "l.jsonl"), "test")
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.headers.get("authorization", ""))
        return httpx.Response(200, json={})

    transport = GuardedTransport(
        budget,
        {("groq", "a"): "ok", ("groq_2", "a"): "ok"},
        inner=lambda: httpx.MockTransport(handler),
        keys=provider_keys(file, {"G": "key-one", "G2": "key-two"}),
    )

    def send(key: str | None) -> None:
        async def go() -> None:
            headers = {"Authorization": f"Bearer {key}"} if key else {}
            async with httpx.AsyncClient(transport=transport) as client:
                url = "https://groq.test/v1/chat/completions"
                await client.post(url, json={"model": "a"}, headers=headers)

        asyncio.run(go())

    return send, budget, sent


def test_each_key_has_its_own_budget_and_never_borrows(tmp_path: Path) -> None:
    send, budget, sent = two_keys(tmp_path)
    one, two = budget.models.get("one"), budget.models.get("two")
    send("key-one")
    send("key-one")
    assert (budget.remaining(one).left, budget.remaining(two).left) == (0, 2)
    with pytest.raises(DailyCapReached, match="one"):
        send("key-one")
    assert sent == ["Bearer key-one"] * 2  # stopped; did not move to key two
    send("key-two")
    assert (budget.remaining(one).left, budget.remaining(two).left) == (0, 1)
    assert "key-one" not in (tmp_path / "l.jsonl").read_text()


def test_request_without_a_known_key_is_refused(tmp_path: Path) -> None:
    send, _, sent = two_keys(tmp_path)
    for key in (None, "someone-elses-key"):
        with pytest.raises(UnapprovedModelError, match="configured key") as error:
            send(key)
        assert "someone-elses-key" not in str(error.value)
    assert sent == []


def test_same_key_twice_is_refused() -> None:
    file = ModelsFile.model_validate(
        {
            "providers": {**PROVIDERS, "groq_2": {**PROVIDERS["groq"], "api_key_env": "G2"}},
            "models": [],
        }
    )
    with pytest.raises(FreeCheckError, match="same key") as error:
        provider_keys(file, {"G": "secret-value", "G2": "secret-value"})
    assert "secret-value" not in str(error.value)


def test_env_file_with_a_repeated_name_is_refused(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("# A=1\nA=secret-1\nB=2\n")
    check_env_file(env)
    check_env_file(tmp_path / "missing")
    env.write_text("A=secret-1\nB=2\nexport A=secret-2\n")
    with pytest.raises(FreeCheckError, match="sets A more than once") as error:
        check_env_file(env)
    assert "secret" not in str(error.value)


def test_a_cross_check_model_cannot_be_ranked_through_another_key() -> None:
    cross = [m(f"c{i}", "groq", f"c{i}", ["cross_check"]) for i in range(3)]
    providers = {**PROVIDERS, "groq_2": {**PROVIDERS["groq"], "api_key_env": "G2"}}
    judge = m("cj", "groq", "cj", ["cross_check_judge"])
    sneaky = m("x", "groq_2", "c0", ["ranked"])
    with pytest.raises(ValidationError, match="must not be cross_check"):
        ModelsFile.model_validate({"providers": providers, "models": [*cross, judge, sneaky]})


# ---------------------------------------------------------------- breaker


def test_three_errors_in_a_row_skip_the_model_for_the_day(tmp_path: Path) -> None:
    client, budget, sent = guarded(tmp_path, lambda r: httpx.Response(404, json={}))
    for _ in range(2):
        assert post(client, "https://or.test/v1", "b:free").status_code == 404
    with pytest.raises(ModelSkipped, match="HTTP 404"):
        post(client, "https://or.test/v1", "b:free")
    with pytest.raises(ModelSkipped):  # refused without being sent or counted
        post(client, "https://or.test/v1", "b:free")
    assert len(sent) == 3
    assert budget.ledger.used_by_provider("or") == 3
    assert list(budget.skipped_today()) == ["r2"]
    assert post(client, "https://groq.test/v1", "a").status_code == 404  # others still run


def test_a_good_answer_ends_the_error_streak(tmp_path: Path) -> None:
    replies = iter([500, 200, 500])
    client, budget, _ = guarded(tmp_path, lambda r: httpx.Response(next(replies), json={}))
    for _ in range(3):
        post(client, "https://or.test/v1", "b:free")
    assert budget.skipped_today() == {}


def test_failed_connections_count_as_errors(tmp_path: Path) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    client, budget, _ = guarded(tmp_path, refuse)
    for _ in range(3):
        with pytest.raises(httpx.ConnectError):
            post(client, "https://or.test/v1", "b:free")
    assert "ConnectError" in budget.skipped_today()["r2"]


def test_a_skip_survives_a_restart_and_ends_the_next_day(tmp_path: Path) -> None:
    clock = [datetime(2026, 12, 29, 6, tzinfo=UTC)]
    path = tmp_path / "breaker.jsonl"
    first = Breaker(path, lambda: clock[0])
    assert [first.failed("or", "b:free", "HTTP 503") for _ in range(3)][:2] == [None, None]
    again = Breaker(path, lambda: clock[0])
    assert "HTTP 503" in (again.skipped("or", "b:free") or "")
    clock[0] += timedelta(days=1)
    assert again.skipped("or", "b:free") is None


def test_waits_until_the_next_request_fits_the_token_limit() -> None:
    headers = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "2000"}
    body = {"max_completion_tokens": 4000, "messages": []}
    assert 15 <= token_wait(headers, body) <= 16  # 2,000 short, refilled at 133 a second
    assert token_wait({**headers, "x-ratelimit-remaining-tokens": "7000"}, body) == 0
    assert token_wait({}, body) == 0  # providers that don't report it


def test_client_data_never_goes_to_providers_that_may_train() -> None:
    terms = {
        "url": "https://x.test/terms",
        "says": "we never train on API data",
        "checked": "2026-12-29",
    }
    base = {
        "api_key_env": "K",
        "free_check": "listed",
        "daily_cap_total": 5,
        "no_training_terms": terms,
    }
    assert Provider(base_url="https://api.groq.com/openai/v1", **base).no_training_terms
    for host in ("generativelanguage.googleapis.com/v1beta/openai", "openrouter.ai/api/v1"):
        with pytest.raises(ValueError, match="must never receive client data"):
            Provider(base_url=f"https://{host}", **base)


def test_the_shipped_client_judge_is_allowed_to_see_client_data() -> None:
    models = load_models_file(Path("config/models.yaml"))
    [judge] = models.by_role(LLMRole.CLIENT_JUDGE)
    fit = {n for n, p in models.providers.items() if p.no_training_terms}
    assert judge.provider in fit and fit == {"groq"}
