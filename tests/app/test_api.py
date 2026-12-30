"""What the API promises any script or page, beyond what the service tests check."""

import json

import httpx

from tests.app.conftest import CASE, Trellis, grade_points
from trellis_app.domain.errors import Unavailable


def test_the_api_serves_no_pages(trellis: Trellis) -> None:
    """The screens are in frontend/. Only the API and its reference answer here."""
    for path in ("/", "/targets", "/packs", "/runs", "/runs/new", "/settings", "/style.css"):
        reply = trellis.http.get(path)
        assert reply.status_code == 404, path
        assert reply.headers["content-type"] == "application/json", path
    assert trellis.http.get("/docs").status_code == 200


def test_one_pack_its_versions_and_its_export(trellis: Trellis) -> None:
    t = trellis
    pack = t.add_pack(CASE, {**CASE, "id": "c2"}, name="Fees")
    assert t.get(f"/packs/{pack}")["name"] == "Fees"
    assert t.post(f"/packs/{pack}/versions", status=201)["version"] == 1
    lines = t.get(f"/packs/{pack}/versions/1/export").splitlines()
    assert {json.loads(line)["id"] for line in lines} == {"c1", "c2"}
    for path in ("/packs/pack_x", "/targets/tgt_x", "/runs/run_x"):
        t.get(path, 404)


async def test_the_worker_and_the_requests_left_today(trellis: Trellis) -> None:
    t = trellis
    assert t.get("/status") == {"worker_running": False}
    target = t.add_target(daily_request_cap=50)["id"]
    await t.finished(target_id=target, client_pack={"pack_id": t.add_pack(CASE)})
    assert t.get("/status") == {"worker_running": True}
    [usage] = t.get("/targets/usage")
    assert usage["target_id"] == target and (usage["limit"], usage["left"]) == (50, 49)


def test_a_missing_catalogue_does_not_block_own_packs(trellis: Trellis) -> None:
    def broken() -> None:
        raise Unavailable("the sample cases can't be read now")

    trellis.app.runs._library.catalogue = broken  # type: ignore[method-assign,assignment]
    trellis.get("/catalogue", 503)
    pack = trellis.add_pack(CASE)
    assert [p["id"] for p in trellis.get("/packs")] == [pack]


async def test_a_stopped_run_has_no_score_and_no_place_in_the_history(trellis: Trellis) -> None:
    t = trellis
    target = t.add_target()["id"]
    pack = {"pack_id": t.add_pack(CASE, {**CASE, "id": "c2"})}
    t.network.answer = lambda _: httpx.Response(503, json={})
    stopped = t.start(target_id=target, client_pack=pack)["run"]["id"]
    await t.work()
    [subject] = t.get(f"/runs/{stopped}/results")["subjects"]
    assert subject["overall"]["pass_rate"] is None and subject["overall"]["not_answered"] == 2
    assert "resume" in t.get(f"/runs/{stopped}")["progress"]["next_step"]
    t.network.answer = lambda body: {"reply": body["q"]}
    done = await t.finished(target_id=target, client_pack=pack)
    history = t.get(f"/targets/{target}/history")
    assert [point["run_id"] for point in history] == [done]


async def test_breakdowns_have_a_score_for_each_tag(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": body["q"]}
    fees = {**CASE, "task": "fees", "language": "hi", "difficulty": "hard"}
    care = {**CASE, "id": "c2", "task": "care", "must_include": ["other"]}
    pack = t.add_pack(fees, care)
    run = await t.finished(target_id=t.add_target()["id"], client_pack={"pack_id": pack})
    [subject] = t.get(f"/runs/{run}/results")["subjects"]
    rates = {k: {tag: s["pass_rate"] for tag, s in v.items()} for k, v in subject["by"].items()}
    assert rates == {
        "task": {"fees": 1.0, "care": 0.0}, "language": {"hi": 1.0, "en": 0.0},
        "difficulty": {"hard": 1.0, "medium": 0.0}, "behaviour": {"answer": 0.5},
    }  # fmt: skip


async def test_a_missed_optional_point_is_reported_and_does_not_fail(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    t.network.judge_reply = grade_points("Points on", reason="no customer care")
    pack = t.add_pack({"id": "c", "question": "q", "rubric": ["Is right", "optional: Points on"]})
    target = t.add_target()["id"]
    run = await t.finished(target_id=target, client_pack={"pack_id": pack}, judge=True)
    [case] = t.get(f"/runs/{run}/cases")
    assert case["verdict"] == "passed"
    needed, extra = case["grades"]
    assert (needed["outcome"], needed["optional"]) == ("passed", False)
    assert (extra["outcome"], extra["optional"]) == ("failed", True)
    assert extra["point"] == "Points on" and extra["reason"] == "no customer care"
    assert len(t.network.models) == 1  # both kinds of point in one request
    made = t.post(f"/runs/{run}/reports", {"format": "json"}, 201)
    report = json.loads(t.http.get(f"/api/v1/reports/{made['id']}/download").text)
    assert [m["reason"] for m in report["optional_missed"]] == ["no customer care"]
