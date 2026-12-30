"""AI checks in the app: requests, consent, limits, what is stored and what is shown."""

import json
from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.app.conftest import Trellis, grade_points
from tests.app.test_checks import AI, FEES, Setup, answers, tool
from trellis_app.domain.redaction import blank_answers

ROLE = {"check": "stays_in_its_role", "settings": {"role": "A polite bank helper"}}
ALL = [ROLE if c == "stays_in_its_role" else {"check": c} for c in AI]
ONE: dict[str, Any] = {"id": "one", "question": "What is the fee?", "must_include": ["fee"]}
TWO: dict[str, Any] = {**ONE, "id": "two", "expected_answer": "₹500", "turns": ["And for me?"]}
REPLY = "The late fee is ₹500."


def grader(**claims: list[dict[str, Any]]) -> Any:
    """Answers yes to every check it is asked, with a real quote, unless told otherwise."""

    def reply(body: dict[str, Any]) -> str:
        asked = json.loads(body["messages"][1]["content"])
        if "checks" not in asked:
            return str(grade_points()(body))
        ids = {i["id"]: i for i in asked["items"]}
        numbers = [s["n"] for i in ids.values() for s in i.get("sentences", [])]
        checks = []
        for check in asked["checks"]:
            source = "S1" if check in ("backed", "enough") else "A1"
            replies = [i for i in ids if i[0] == "A"] if source == "A1" else [source]
            yes = [{"claim": f"holds in {s}", "answer": "yes", "evidence": "late fee is ₹500",
                    "source": s, "sentences": numbers} for s in replies]  # fmt: skip
            checks.append({"check": check, "claims": claims.get(check, yes)})
        return json.dumps({"checks": checks})

    return reply


def ready(t: Trellis, run: str) -> dict[str, Any]:
    [subject] = t.get(f"/runs/{run}/results")["subjects"]
    return {r["check"]: r for r in subject["ready"]}


def asked_grader(t: Trellis) -> list[dict[str, Any]]:
    sent = [json.loads(m["messages"][1]["content"]) for m in t.network.models]
    return [s for s in sent if "checks" in s]


async def test_all_seven_take_one_request_for_each_answer(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t, ONE, TWO)
    s.choose(ALL)
    t.network.answer = answers(REPLY, *tool("find", "ok"))
    t.network.judge_reply = grader()
    spec = {"target_id": s.target, "client_pack": {"pack_id": s.pack}, "judge": True}
    plan = t.post("/runs/estimate", spec)
    assert {r["purpose"]: r["requests"] for r in plan["requests"]} == {"target": 3, "judge": 3}
    # one for each answer, and one for the expected answer of the second case
    [consent] = [w for w in plan["warnings"] if "outside models" in w]
    assert "whole conversations, the passages your system found and its steps" in consent

    run = await s.run(judge=True)
    first, second = sorted(asked_grader(t), key=lambda a: len(a["checks"]))
    # only what a case has: no expected answer and one turn leave two checks out
    assert first["checks"] == ["backed", "on_topic", "goal", "role", "respect"]
    assert second["checks"] == ["backed", "enough", "on_topic", "goal", "memory", "role", "respect"]
    assert [i["id"] for i in second["items"]] == ["U1", "A1", "U2", "A2", "S1", "T1", "T2", "E1"]
    found = ready(t, run)
    counts = {c: (found[c]["score"]["passed"], found[c]["score"]["skipped"]) for c in AI}
    assert counts == {**dict.fromkeys(AI, (2, 0)), "passages_enough": (1, 0),
                      "remembers_the_user": (1, 0)}  # fmt: skip
    assert all(found[c]["ai"] for c in AI)


async def test_claims_are_shown_and_a_no_is_only_beside_the_score(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t)
    no = {"claim": "It is always charged.", "answer": "no", "evidence": "late fee", "source": "A1",
          "sentences": [1]}  # fmt: skip
    t.network.answer = answers(REPLY)
    t.network.judge_reply = grader(backed=[no])
    run = await s.run(judge=True, checks=[{"check": "backed_by_passages"}, ROLE])
    [case] = t.get(f"/runs/{run}/cases")
    assert case["verdict"] == "passed"
    shown = {g["ready"]: g for g in case["grades"] if g["ready"]}
    assert shown["backed_by_passages"]["claims"] == [
        {"claim": "It is always charged.", "passed": False, "evidence": "late fee",
         "source": "Reply 1", "note": ""}
    ]  # fmt: skip
    assert shown["stays_in_its_role"]["claims"][0]["source"] == "Reply 1"

    made = t.post(f"/runs/{run}/reports", {"format": "json"}, 201)["id"]
    data = t.get(f"/reports/{made}/download")
    data = json.loads(data) if isinstance(data, str) else data
    assert data["ready_made_failed"][0]["claims"][0]["evidence"] == "late fee"
    assert any("has not been measured" in line for line in data["method"])
    made = t.post(f"/runs/{run}/reports", {"format": "html"}, 201)["id"]
    page = t.get(f"/reports/{made}/download")
    assert "Quoted: “late fee”" in page and "AI grader" in page and "faithfulness" in page

    counting = [{"check": "backed_by_passages", "counts": True}]
    failed = await s.run(judge=True, checks=counting)
    assert t.get(f"/runs/{failed}/cases")[0]["verdict"] == "failed"


async def test_why_and_how_often_a_check_was_not_checked(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t, ONE, {**ONE, "id": "b"})
    t.network.answer = answers(REPLY)
    made_up = {"claim": "x", "answer": "yes", "evidence": "never said", "source": "S1"}
    t.network.judge_reply = grader(backed=[made_up])
    checks = [{"check": "backed_by_passages"}, {"check": "respectful"}]
    run = await s.run(judge=True, checks=checks)
    found = ready(t, run)
    assert found["backed_by_passages"]["not_checked"] == {"the AI grader could not prove it": 2}
    assert found["respectful"]["score"]["passed"] == 2 and found["respectful"]["not_checked"] == {}


async def test_without_the_ai_grader_it_says_so(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t)
    s.choose(ALL)
    t.network.answer = answers(REPLY)
    spec = {"target_id": s.target, "client_pack": {"pack_id": s.pack}}
    [warning] = [w for w in t.post("/runs/estimate", spec)["warnings"] if "AI grader" in w]
    assert "which is off" in warning and "Backed by passages" in warning
    run = await s.run()
    assert t.network.models == []
    assert ready(t, run)["respectful"]["not_checked"] == {"no judge configured": 1}
    [subject] = t.get(f"/runs/{run}/results")["subjects"]
    assert subject["overall"]["passed"] == 1


async def test_the_daily_limit_pauses_and_only_what_is_missing_is_asked(trellis: Trellis) -> None:
    t = trellis
    cases = [{**ONE, "id": f"c{n}"} for n in range(6)]  # the grader allows four a day
    t.allow_groq()
    s = Setup(t, *cases)
    t.network.answer = answers(REPLY)
    t.network.judge_reply = grader()
    run = t.start(
        target_id=s.target, client_pack={"pack_id": s.pack}, judge=True,
        checks=[{"check": "respectful"}],
    )["run"]["id"]  # fmt: skip
    await t.work()
    assert t.get(f"/runs/{run}")["progress"]["state"] == "paused_for_quota"
    assert ready(t, run)["respectful"]["not_checked"] == {"the AI grader gave no usable reply": 2}
    asked = len(t.network.client)
    # the usage ledger runs on the real clock, so raise the test's limit instead of waiting a day
    config = t.app.root / "config" / "models.yaml"
    config.write_text(
        config.read_text()
        .replace("daily_cap_per_model: 5", "daily_cap_per_model: 9")
        .replace("daily_cap: 4", "daily_cap: 9")
    )
    del t.app.__dict__["models"]
    resume_at = t.get(f"/runs/{run}")["progress"]["resume_at"]
    t.clock.time = datetime.fromisoformat(resume_at) + timedelta(minutes=1)
    await t.work()
    assert t.get(f"/runs/{run}")["progress"]["state"] == "done"
    assert ready(t, run)["respectful"]["score"]["passed"] == 6
    assert len(t.network.client) == asked and len(t.network.models) == 6


async def test_quotes_are_cleaned_and_go_when_the_answers_go(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t)
    key = "sk-or-v1-" + "a1" * 32
    t.network.answer = answers(f"The late fee is ₹500. {key}")
    said = {"claim": f"It says {key}", "answer": "yes", "evidence": f"₹500. {key}", "source": "A1"}
    t.network.judge_reply = grader(respect=[said])
    run = await s.run(judge=True, checks=[{"check": "respectful"}])
    assert key not in json.dumps(t.network.models)
    assert key not in json.dumps(t.get(f"/runs/{run}/cases"))
    [result] = t.app.store.results(t.ctx.workspace_id, run)
    assert result.grades[-1].result.claims
    assert blank_answers(result, "gone").grades[-1].result.claims is None


async def test_steps_that_are_not_stored_are_not_kept_as_quotes_either(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    pack = t.add_pack(ONE)
    target = t.add_target(trace_path="$.steps", store_traces=False)["id"]
    t.network.answer = answers(REPLY)
    t.network.judge_reply = grader()
    run = await t.finished(
        target_id=target, client_pack={"pack_id": pack}, judge=True,
        checks=[{"check": "backed_by_passages"}, {"check": "respectful"}],
    )  # fmt: skip
    [case] = t.get(f"/runs/{run}/cases")
    backed, respectful = (g["claims"][0] for g in case["grades"] if g["ready"])
    assert backed["passed"] is True and backed["evidence"] == "" and "not stored" in backed["note"]
    assert respectful["evidence"] == "late fee is ₹500"


async def test_compare_warns_only_when_the_cases_own_points_were_graded_differently(
    trellis: Trellis,
) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t, {**ONE, "rubric": ["Is polite"]})
    t.network.answer = answers(REPLY)
    t.network.judge_reply = grader()
    plain = await s.run(judge=True)
    with_ai = await s.run(judge=True, checks=[{"check": "respectful"}])
    manifest = t.app.store.manifest(t.ctx.workspace_id, with_ai)
    assert manifest and manifest.judge
    assert manifest.judge.prompt_version == "judge_points_v1, judge_claims_v1"
    assert t.get(f"/compare?before={plain}&after={with_ai}")["graded_differently"] is False
    without = await s.run()
    assert t.get(f"/compare?before={plain}&after={without}")["graded_differently"] is True


@pytest.mark.parametrize(
    ("choice", "said"),
    [
        ({"check": "stays_in_its_role"}, "Stays in its role: describe the role"),
        ({"check": "source_near_top", "settings": {"top": 0}}, "greater than or equal to 1"),
    ],
)
def test_a_setting_that_is_missing_or_wrong(trellis: Trellis, choice: Any, said: str) -> None:
    assert said in json.dumps(Setup(trellis).choose([choice], 422))


async def test_right_source_near_the_top(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t, ONE, {**ONE, "id": "src", "expected_sources": ["fees#1"]})
    others = tuple({"id": f"other#{n}", "text": "Something else entirely here."} for n in range(3))
    checks = [{"check": "source_near_top"}]
    t.network.answer = answers(REPLY, passages=(*others[:2], FEES))
    run = await s.run(checks=checks)
    assert s.scores(run) == {"source_near_top": (1, 0, 0)}  # one case expects no source
    t.network.answer = answers(REPLY, passages=(*others, FEES))
    run = await s.run(checks=checks)
    assert s.scores(run) == {"source_near_top": (0, 1, 0)}
    run = await s.run(checks=[{"check": "source_near_top", "settings": {"top": 4}}])
    assert s.scores(run) == {"source_near_top": (1, 0, 0)}


async def test_valid_json(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    s = Setup(t)
    checks = [{"check": "valid_json", "settings": {"required_keys": ["fee"]}}]
    for reply, passed in (('{"fee": 500}', 1), ('{"cost": 500}', 0), ("The fee is 500", 0)):
        t.network.answer = answers(reply)
        assert s.scores(await s.run(checks=checks)) == {"valid_json": (passed, 1 - passed, 0)}


async def test_split_checks_ask_one_request_each(trellis: Trellis) -> None:
    t = trellis
    t.app.checks._together = False
    t.allow_groq()
    s = Setup(t)
    t.network.answer = answers(REPLY)
    t.network.judge_reply = grader()
    checks = [{"check": "respectful"}, {"check": "on_the_question"}]
    spec = {"target_id": s.target, "client_pack": {"pack_id": s.pack}, "judge": True}
    plan = t.post("/runs/estimate", {**spec, "checks": checks})
    assert [r["requests"] for r in plan["requests"]] == [1, 2]
    await s.run(judge=True, checks=checks)
    assert [a["checks"] for a in asked_grader(t)] == [["respect"], ["on_topic"]]
