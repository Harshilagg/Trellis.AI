"""Jobs: quotas, crashes, cancellation, failures, judges and models."""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

from tests.app.conftest import CASE, ENV, Trellis
from trellis_app.domain.models import Job, WorkspaceSettings
from trellis_worker.main import build_worker


class Killed(BaseException):
    """Not an error the engine handles."""


def cases(n: int) -> list[dict[str, Any]]:
    return [{"id": f"c{i}", "question": f"hello {i}", "must_include": ["hello"]} for i in range(n)]


def progress(t: Trellis, run: str) -> dict[str, Any]:
    return t.get(f"/runs/{run}")["progress"]


async def test_daily_cap_pauses_and_goes_on_without_asking_twice(trellis: Trellis) -> None:
    t = trellis
    target = t.add_target(daily_request_cap=3)["id"]
    pack = t.add_pack(*cases(5))
    estimate = t.post("/runs/estimate", {"target_id": target, "client_pack": {"pack_id": pack}})
    assert estimate["days"] == 2 and "about 2 days" in estimate["in_words"]
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    await t.work()
    state = progress(t, run)
    assert state["state"] == "paused_for_quota" and state["done"] == 3
    assert state["resume_at"] > t.clock.now().isoformat() and "by itself" in state["next_step"]
    await t.work()
    assert len(t.network.client) == 3  # nothing before the resume time
    t.clock.forward(hours=24, minutes=1)
    await t.work()
    assert progress(t, run)["state"] == "done"
    asked = [json.loads(r.content)["q"] for r in t.network.client]
    assert sorted(asked) == sorted(c["question"] for c in cases(5))


async def test_a_crashed_worker_is_replaced_and_nothing_is_asked_twice(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(*cases(6))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    seen = 0

    def dies_after_three(body: dict[str, Any]) -> Any:
        nonlocal seen
        seen += 1
        if seen > 3:
            raise Killed  # like a killed process: no clean-up is saved
        return {"reply": body["q"]}

    t.network.answer = dies_after_three
    job = t.app.store.claim_job("w-old", t.clock.now(), t.clock.now() - timedelta(minutes=1))
    assert isinstance(job, Job)

    class Silent:
        def on_start(self, total: int, already_done: int) -> None: ...
        def on_result(self, result: Any) -> None: ...

    with pytest.raises(Killed):
        await t.worker._runner(job).run(job, Silent())
    await asyncio.sleep(0.05)  # let answers already on their way land
    saved = len(t.app.store.results(t.ctx.workspace_id, run))
    assert 1 <= saved <= 3 and progress(t, run)["state"] == "running"

    t.network.answer = lambda body: {"reply": body["q"]}
    before = len(t.network.client)
    assert not await t.worker.run_once()  # the old worker may still be alive
    t.clock.forward(minutes=2)
    await t.work()
    assert progress(t, run)["state"] == "done"
    assert len(t.network.client) - before == 6 - saved
    assert len(t.app.store.results(t.ctx.workspace_id, run)) == 6


async def test_cancel_stops_a_running_job_and_keeps_answers(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(*cases(20))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    worker = build_worker(t.app, ENV, httpx.MockTransport(slow(t)))
    worker._beat_s = 0.02
    working = asyncio.create_task(worker.run_once())
    while not t.app.store.results(t.ctx.workspace_id, run):
        await asyncio.sleep(0.01)
    assert t.post(f"/runs/{run}/cancel")["progress"]["state"] == "cancelled"
    await asyncio.wait_for(working, 5)
    kept = len(t.app.store.results(t.ctx.workspace_id, run))
    assert 0 < kept < 20 and progress(t, run)["state"] == "cancelled"
    t.post(f"/runs/{run}/cancel", status=409)
    t.post(f"/runs/{run}/resume")
    await t.work()
    assert progress(t, run)["state"] == "done"


def slow(t: Trellis) -> Any:
    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.02)
        return await t.network(request)

    return answer


async def test_deleting_data_during_a_run_leaves_nothing_behind(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(*cases(20))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    workspace = t.ctx.workspace_id
    worker = build_worker(t.app, ENV, httpx.MockTransport(slow(t)))
    worker._beat_s = 0.02
    working = asyncio.create_task(worker.run_once())
    while not t.app.store.results(workspace, run):
        await asyncio.sleep(0.01)
    t.post("/delete-all-data", {"confirm": "delete all data"})
    await asyncio.wait_for(working, 5)
    assert t.get("/runs") == []
    assert t.app.store._all("SELECT COUNT(*) FROM results")[0][0] == 0


async def test_a_stopped_worker_puts_its_job_back(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(*cases(20))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    working = asyncio.create_task(
        build_worker(t.app, ENV, httpx.MockTransport(slow(t))).run_forever()
    )
    while not t.app.store.results(t.ctx.workspace_id, run):
        await asyncio.sleep(0.01)
    working.cancel()
    with pytest.raises(asyncio.CancelledError):
        await working
    assert progress(t, run)["state"] == "queued"


async def test_one_job_at_a_time_per_workspace(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(CASE)
    for _ in range(2):
        t.start(target_id=target, client_pack={"pack_id": pack})
    now = t.clock.now()
    assert t.app.store.claim_job("a", now, now - timedelta(minutes=1))
    assert t.app.store.claim_job("b", now, now - timedelta(minutes=1)) is None


async def test_a_dead_system_fails_the_run_quickly(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda _: httpx.Response(500, json={"error": "down"})
    target, pack = t.add_target(kind="agent")["id"], t.add_pack(*cases(30))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    await t.work()
    state = progress(t, run)
    assert state["state"] == "failed" and "5 times in a row" in state["message"]
    assert len(t.network.client) <= 6
    t.network.answer = lambda body: {"reply": body["q"]}
    t.post(f"/runs/{run}/resume")
    await t.work()
    assert progress(t, run)["state"] == "done" and progress(t, run)["errors"] == 0


def refused_connection(_: Any) -> Any:
    return httpx.ConnectError("connection refused")


def no_reply(_: Any) -> Any:
    return httpx.ReadTimeout("too slow")


def status(code: int) -> Any:
    return lambda _: httpx.Response(code, json={})


@pytest.mark.parametrize("down", [status(503), status(429), refused_connection, no_reply])
async def test_an_unavailable_system_never_lowers_the_score(trellis: Trellis, down: Any) -> None:
    t = trellis
    t.network.answer = lambda body: (
        down(body) if body["q"] in ("hello 1", "hello 3") else {"reply": body["q"]}
    )
    target, pack = t.add_target(kind="agent")["id"], t.add_pack(*cases(4))
    run = await t.finished(target_id=target, client_pack={"pack_id": pack})
    state = progress(t, run)
    assert (state["errors"], state["not_answered"]) == (0, 2)
    assert "2 cases not answered" in state["message"]
    overall = t.get(f"/runs/{run}/results")["subjects"][0]["overall"]
    assert (overall["passed"], overall["decided"], overall["not_answered"]) == (2, 2, 2)
    assert overall["pass_rate"] == 1.0
    missing = t.get(f"/runs/{run}/cases?verdict=not_answered")
    assert [c["case_id"] for c in missing] == ["c1", "c3"]
    for kind in ("html", "json"):
        report = t.post(f"/runs/{run}/reports", {"format": kind}, 201)["id"]
        text = t.get(f"/reports/{report}/download")
        assert "c3" in str(text) and ("Not answered (2)" in str(text) or kind == "json")
    t.network.answer = lambda body: {"reply": body["q"]}
    t.post(f"/runs/{run}/resume")
    await t.work()
    assert progress(t, run)["not_answered"] == 0 and len(t.network.client) == 6


async def test_an_outage_stops_the_run_and_gives_no_result(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = status(503)
    target, pack = t.add_target(kind="agent")["id"], t.add_pack(*cases(30))
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    await t.work()
    state = progress(t, run)
    assert state["state"] == "target_unavailable" and "503" in state["message"]
    subject = t.get(f"/runs/{run}/results")["subjects"][0]
    for score in (subject["overall"], subject["by"]["task"]["general"]):
        assert score["decided"] == 0
        assert score["pass_rate"] is score["low"] is score["high"] is None
    t.network.answer = lambda body: {"reply": body["q"]}
    t.post(f"/runs/{run}/resume")
    await t.work()
    assert progress(t, run)["state"] == "done"


async def test_other_errors_still_count_but_are_no_result_alone(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target(kind="agent")["id"], t.add_pack(*cases(2))
    t.network.answer = status(500)
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    await t.work()
    assert progress(t, run)["state"] == "failed"
    overall = t.get(f"/runs/{run}/results")["subjects"][0]["overall"]
    assert (overall["errors"], overall["pass_rate"], overall["high"]) == (2, None, None)
    t.network.answer = lambda b: {"reply": b["q"]} if b["q"] == "hello 0" else status(500)(b)
    t.post(f"/runs/{run}/resume")
    await t.work()
    overall = t.get(f"/runs/{run}/results")["subjects"][0]["overall"]
    assert (overall["errors"], overall["pass_rate"]) == (1, 0.5)


async def test_an_agent_is_never_asked_twice_but_a_chatbot_is(trellis: Trellis) -> None:
    t = trellis
    pack = t.add_pack(CASE)
    for kind, calls in (("agent", 1), ("chatbot", 2)):
        t.network.client.clear()
        t.network.answer = lambda _: httpx.Response(503, json={})
        target = t.add_target(name=kind, kind=kind)["id"]
        run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
        await t.work()
        assert len(t.network.client) == calls
        assert "every request failed" in progress(t, run)["message"]
        assert progress(t, run)["state"] == "target_unavailable"


async def test_judge_waits_for_its_limit_and_answers_are_not_asked_again(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    asked = [{"id": f"j{i}", "question": f"q{i}", "expected_answer": "a"} for i in range(6)]
    target, pack = t.add_target()["id"], t.add_pack(*asked)
    spec = {"target_id": target, "client_pack": {"pack_id": pack}, "judge": True}
    lines = {r["purpose"]: r for r in t.post("/runs/estimate", spec)["requests"]}
    assert (lines["judge"]["requests"], lines["judge"]["days"]) == (6, 2)
    run = t.start(**spec)["run"]["id"]
    await t.work()
    state = progress(t, run)
    assert state["state"] == "paused_for_quota" and "judge" in state["message"]
    assert (len(t.network.client), len(t.network.models)) == (6, 4)
    # the ledger uses the real clock, so its 24 hours can't be skipped: raise the cap instead
    config = t.app.root / "config" / "models.yaml"
    config.write_text(
        config.read_text()
        .replace("daily_cap_per_model: 5", "daily_cap_per_model: 9")
        .replace("daily_cap: 4", "daily_cap: 9")
    )
    del t.app.__dict__["models"]
    t.clock.time = datetime.fromisoformat(state["resume_at"]) + timedelta(minutes=1)
    await t.work()
    assert progress(t, run)["state"] == "done"
    assert (len(t.network.client), len(t.network.models)) == (6, 6)
    view = t.get(f"/runs/{run}/cases/j0")[0]
    assert view["verdict"] == "passed" and view["grades"][0]["reason"] == "matches"


async def test_a_judge_that_never_makes_sense_does_not_loop(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    t.network.judge_reply = lambda _: "no idea"
    pack = t.add_pack({"id": "j", "question": "q", "expected_answer": "a"})
    run = t.start(target_id=t.add_target()["id"], client_pack={"pack_id": pack}, judge=True)
    await t.work()
    state = progress(t, run["run"]["id"])
    assert state["state"] == "done" and "could not be judged" in state["message"]


async def test_models_on_trellis_cases_go_through_the_guard(trellis: Trellis) -> None:
    t = trellis
    run = await t.finished(models=["free-model"], trellis=[{"sector": "bfsi"}])
    subject = t.get(f"/runs/{run}/results")["subjects"][0]
    assert subject["overall"]["pass_rate"] == 1.0
    assert subject["by"]["subsector"]["payments"]["passed"] == 2
    assert t.get(f"/runs/{run}/cases")[0]["quotes"] == ["Notice of 30 days."]
    left = {m["name"]: m["left"] for m in t.get("/models")["models"]}
    assert left == {"free-model": 3}  # counted in the shared ledger
    assert len(t.get("/models/free-model/history")) == 1


async def test_a_billing_message_stops_the_run_for_good(trellis: Trellis) -> None:
    t = trellis
    t.network.model_reply = lambda _: httpx.Response(402, json={"error": "add credits"})
    run = t.start(models=["free-model"], trellis=[{"sector": "bfsi"}])["run"]["id"]
    await t.work()
    assert progress(t, run)["state"] == "failed" and "billing" in progress(t, run)["message"]
    assert len(t.network.models) <= 2


async def test_traces_can_be_graded_but_not_stored(trellis: Trellis) -> None:
    t = trellis
    trace = {"steps": [{"type": "tool_call", "name": "refund", "arguments": {}}]}
    t.network.answer = lambda _: {"reply": "ok", "trace": trace}
    pack = t.add_pack({"id": "r", "question": "q", "expected_tools": [{"tool": "refund"}]})
    for keep in (True, False):
        target = t.add_target(name=str(keep), trace_path="$.trace", store_traces=keep)["id"]
        run = await t.finished(target_id=target, client_pack={"pack_id": pack})
        view = t.get(f"/runs/{run}/cases")[0]
        assert view["verdict"] == "passed" and (view["trace"] is not None) is keep


async def test_without_a_trace_tool_checks_are_skipped_never_passed(trellis: Trellis) -> None:
    t = trellis
    pack = t.add_pack(
        {"id": "r", "question": "q", "expected_tools": [{"tool": "x", "called": False}]}
    )
    run = await t.finished(target_id=t.add_target()["id"], client_pack={"pack_id": pack})
    assert t.get(f"/runs/{run}/cases")[0]["verdict"] == "skipped"


async def test_client_data_only_goes_to_the_client_judge(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    pack = t.add_pack({"id": "j", "question": "q", "expected_answer": "a"})
    target = t.add_target()["id"]
    run = await t.finished(target_id=target, client_pack={"pack_id": pack}, judge=True)
    await t.finished(target_id=target, trellis=[{"sector": "bfsi"}], judge=True)
    assert {m["model"] for m in t.network.models} == {"c/judge"}
    assert t.get(f"/runs/{run}")["run"]["judge"] == "client-judge"


async def test_withdrawing_consent_stops_open_runs(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    asked = [{"id": f"j{i}", "question": "q", "expected_answer": "a"} for i in range(6)]
    pack = t.add_pack(*asked)
    spec = {"target_id": t.add_target()["id"], "client_pack": {"pack_id": pack}}
    judged = t.start(**spec, judge=True)["run"]["id"]
    await t.work()
    assert progress(t, judged)["state"] == "paused_for_quota"
    plain = t.start(**spec)["run"]["id"]
    t.put("/settings", {"allow_outside_processing": False, "outside_providers": ["groq"]})
    assert progress(t, judged)["state"] == "cancelled" and progress(t, plain)["state"] == "queued"
    t.post(f"/runs/{judged}/resume", status=409)


async def test_the_worker_checks_consent_itself(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    pack = t.add_pack({"id": "j", "question": "q", "expected_answer": "a"})
    run = t.start(target_id=t.add_target()["id"], client_pack={"pack_id": pack}, judge=True)
    workspace = t.app.store.workspace(t.ctx.workspace_id)
    t.app.store.save_workspace(
        workspace.model_copy(update={"settings": WorkspaceSettings()})
    )  # behind the API
    await t.work()
    state = progress(t, run["run"]["id"])
    assert state["state"] == "failed" and "no longer be sent to groq" in state["message"]
    assert t.network.client == t.network.models == []
