"""Reset before each run: when it is called, with what, and what happens if it fails."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from tests.app.conftest import CASE, TARGET, Trellis

AGENT: dict[str, Any] = {"kind": "agent", "reset_url": "/reset"}
MORE = {**CASE, "id": "c2"}


def paths(t: Trellis) -> list[str]:
    return [f"{r.method} {r.url.path}" for r in t.network.client]


def start(t: Trellis, target: str, *cases: dict[str, Any]) -> str:
    pack = t.add_pack(*(cases or (CASE, MORE)))
    run: str = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    return run


def progress(t: Trellis, run: str) -> dict[str, Any]:
    found: dict[str, Any] = t.get(f"/runs/{run}")["progress"]
    return found


async def test_the_reset_comes_once_before_the_first_question(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": "hello"} if "q" in body else {"ok": True}
    target = t.add_target(key="client-key-123", **AGENT)["id"]
    t.post(f"/targets/{target}/test")
    assert paths(t) == ["POST /chat"]  # testing the connection must not delete anything
    run = start(t, target)
    await t.work()
    assert progress(t, run)["state"] == "done"
    assert paths(t)[1:] == ["POST /reset", "POST /chat", "POST /chat"]
    assert t.network.client[1].headers["authorization"] == "Bearer client-key-123"
    left = t.get(f"/targets/{target}")["daily_request_cap"] - 4
    usage = {u["target_id"]: u["left"] for u in t.get("/targets/usage")}
    assert usage[target] == left  # the reset counts too


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(302, headers={"location": "https://client.test/x"}), "HTTP 302"),
        (httpx.ConnectError("refused"), "can't reach this address"),
        (httpx.ReadTimeout("slow"), "no reply within 60 seconds"),
    ],
)
async def test_a_failed_reset_stops_the_run_before_any_question(
    trellis: Trellis, reply: Any, why: str
) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": "hello"} if "q" in body else reply
    target = t.add_target(**{**AGENT, "reset_url": "/reset?code=private"})["id"]
    run = start(t, target)
    await t.work()
    state = progress(t, run)
    assert state["state"] == "failed" and why in state["message"]
    assert "no question was asked" in state["message"] and "/reset" in state["message"]
    assert "private" not in state["message"]
    assert paths(t) == ["POST /reset"]
    # once it works, resuming resets first and then asks
    t.network.answer = lambda body: {"reply": "hello"} if "q" in body else {"ok": True}
    t.post(f"/runs/{run}/resume")
    await t.work()
    assert progress(t, run)["state"] == "done"
    assert paths(t)[1:] == ["POST /reset", "POST /chat", "POST /chat"]


async def test_a_run_that_goes_on_is_not_reset_again(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": "hello"} if "q" in body else {"ok": True}
    target = t.add_target(**AGENT, daily_request_cap=2)["id"]
    run = start(t, target)
    await t.work()
    assert progress(t, run)["state"] == "paused_for_quota"  # the reset took one of the two
    t.clock.forward(hours=24, minutes=1)
    await t.work()
    assert progress(t, run)["state"] == "done"
    assert paths(t).count("POST /reset") == 1


async def test_the_key_is_not_sent_to_another_host(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": "hello"} if "q" in body else {"ok": True}
    address = "https://client.test:8443/reset"
    target = t.add_target(key="client-key-123", kind="agent", reset_url=address,
                          reset_method="DELETE")["id"]  # fmt: skip
    start(t, target)
    await t.work()
    assert paths(t)[0] == "DELETE /reset"
    assert "authorization" not in t.network.client[0].headers


def test_the_estimate_counts_the_reset_and_recommends_one(trellis: Trellis) -> None:
    t = trellis
    pack = {"pack_id": t.add_pack(CASE)}
    with_reset = t.add_target(**AGENT)["id"]
    seen = t.post("/runs/estimate", {"target_id": with_reset, "client_pack": pack})
    assert seen["requests"][0]["requests"] == 2
    assert "is reset before the first question: POST https://client.test/reset" in str(seen)
    without = t.add_target(name="Other", kind="agent")["id"]
    seen = t.post("/runs/estimate", {"target_id": without, "client_pack": pack})
    assert seen["requests"][0]["requests"] == 1 and "Reset before each run" in str(seen)
    bot = t.add_target(name="Bot")["id"]
    assert "eset" not in str(t.post("/runs/estimate", {"target_id": bot, "client_pack": pack}))


@pytest.mark.parametrize(
    ("address", "part"),
    [
        ("reset", "full http"),
        ("//elsewhere.test/reset", "full http"),
        ("https://me:pw@client.test/reset", "user name or password"),
        ("https://groq.test/reset", "free models only"),
    ],
)
def test_bad_reset_addresses_are_refused(trellis: Trellis, address: str, part: str) -> None:

    seen = trellis.http.post("/api/v1/targets", json={"target": {**TARGET, "reset_url": address}})
    assert seen.status_code in (400, 422) and part in seen.text
