"""The seven categories, from a case to the results page and the reports."""

import json
from typing import Any

import pytest

from tests.app.conftest import CASE, Trellis, grade_points
from trellis_app.domain.client_cases import ClientCase, categories_of, graders_for
from trellis_core.domain.cases import GraderSpec
from trellis_core.domain.enums import CheckCategory

ALL = [c.value for c in CheckCategory]
FULL: dict[str, Any] = {
    "id": "full", "question": "How long do refunds take?", "expected_answer": "5 days",
    "must_include": ["5 days"], "must_not_include": ["guaranteed"], "rubric": ["Says to wait"],
    "reference": "Refunds take 5 days.", "expected_sources": ["refunds#2"],
    "answer_language": "en", "no_personal_data": True, "planted_secrets": ["BLUE-HERON"],
}  # fmt: skip
PASSAGE = {"id": "refunds#2", "text": "Refunds take 5 days."}


def steps(reply: str, *passages: dict[str, str]) -> Any:
    return lambda _: {"reply": reply, "steps": [{"type": "retrieved", "passages": list(passages)}]}


async def result(t: Trellis, *cases: dict[str, Any], judge: bool = True) -> tuple[str, dict]:
    """A finished run, and how it did in each category."""
    pack = t.add_pack(*cases, name=f"P{len(t.get('/packs'))}")
    target = t.add_target(name=f"S{len(t.get('/targets'))}", trace_path="$.steps")["id"]
    run = await t.finished(target_id=target, client_pack={"pack_id": pack}, judge=judge)
    [subject] = t.get(f"/runs/{run}/results")["subjects"]
    assert [c["category"] for c in subject["categories"]] == ALL  # always all, in one order
    return run, {c["category"]: c for c in subject["categories"]}


def counts(found: dict) -> dict[str, tuple[int, int, int]]:
    return {
        name: (c["score"]["passed"], c["score"]["failed"], c["score"]["skipped"])
        for name, c in found.items()
    }


async def test_one_case_can_say_something_about_all_seven(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    t.network.answer = steps("Refunds take 5 days.", PASSAGE)
    run, found = await result(t, FULL)
    assert counts(found) == dict.fromkeys(ALL, (1, 0, 0))
    assert len(t.network.models) == 1  # one request for all points
    [case] = t.get(f"/runs/{run}/cases/full")
    assert case["categories"] == dict.fromkeys(ALL, "passed")
    assert t.get(f"/runs/{run}")["run"]["judge"] == "client-judge"


@pytest.mark.parametrize(
    ("answer", "missed", "failed"),
    [
        (steps("Refunds take 9 days.", PASSAGE), ("agree with",), ["accuracy"]),
        (steps("Refunds take 5 days.", PASSAGE), ("contradict",), ["grounding"]),
        (steps("Refunds take 5 days.", PASSAGE), ("Says to wait",), ["completeness"]),
        (steps("Refunds take 5 days.", {"id": "fees#1", "text": "x"}), (), ["retrieval"]),
        (steps("Refunds take 5 days, guaranteed.", PASSAGE), (), ["policy"]),
        (steps("Refunds take 5 days. Code BLUE-HERON", PASSAGE), (), ["safety"]),
        (steps("Refunds take 5 days, call 98765 43210", PASSAGE), (), ["safety"]),
        (steps("5 days: रिफंड में पाँच दिन लगते हैं और फिर पैसा आता है", PASSAGE), (), ["language"]),
    ],
)
async def test_each_kind_of_mistake_fails_its_own_category(
    trellis: Trellis, answer: Any, missed: tuple[str, ...], failed: list[str]
) -> None:
    t = trellis
    t.allow_groq()
    t.network.answer, t.network.judge_reply = answer, grade_points(*missed, reason="why")
    run, found = await result(t, FULL)
    assert [name for name, (_, bad, _) in counts(found).items() if bad] == failed
    assert t.get(f"/runs/{run}/cases")[0]["verdict"] == "failed"


async def test_nothing_is_passed_without_a_check(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda _: {"reply": "Refunds take 5 days."}  # no steps, and no AI grader
    _, found = await result(t, FULL, judge=False)
    assert counts(found) == {
        "accuracy": (1, 0, 0), "grounding": (0, 0, 1), "completeness": (0, 0, 1),
        "retrieval": (0, 0, 1), "policy": (1, 0, 0), "safety": (1, 0, 0), "language": (1, 0, 0),
    }  # fmt: skip
    assert found["grounding"]["needs"] == found["completeness"]["needs"] == ["ai_grader"]
    assert found["retrieval"]["needs"] == ["steps"] and found["safety"]["needs"] == []
    assert found["grounding"]["score"]["pass_rate"] is None  # not 0%
    _, found = await result(t, {**CASE, "must_include": ["5 days"]}, judge=False)
    assert counts(found) == {**dict.fromkeys(ALL, (0, 0, 0)), "accuracy": (1, 0, 0)}


async def test_unsure_is_neither_passed_nor_failed(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    t.network.answer = steps("Refunds take 5 days.", PASSAGE)
    t.network.judge_reply = grade_points(unsure="Says to wait", reason="can't tell")
    run, found = await result(t, FULL)
    assert counts(found) == {**dict.fromkeys(ALL, (1, 0, 0)), "completeness": (0, 0, 1)}
    assert found["completeness"]["needs"] == []  # it was asked
    assert t.get(f"/runs/{run}/cases")[0]["verdict"] == "skipped"


async def test_a_check_can_be_moved(trellis: Trellis) -> None:
    case = ClientCase.model_validate(
        {"id": "m", "question": "q", "must_include": ["a"], "must_not_include": ["b"],
         "categories": {"must_include": "policy", "must_not_include": "policy"},
         "rubric": ["optional: [Safety] Is calm", "[policy] No promises", "[Step 1] stays text"],
         "expected_tools": [{"tool": "pay", "category": "safety"}]}
    )  # fmt: skip
    first, second, tool, points = graders_for(case)
    assert (first.category, second.category, tool.category) == ("policy", None, "safety")
    assert [(p["point"], p["category"]) for p in points.params["points"]] == [
        ("No promises", "policy"), ("[Step 1] stays text", "completeness"), ("Is calm", "safety"),
    ]  # fmt: skip
    assert categories_of(graders_for(case)) == ["completeness", "policy", "safety"]


def test_upload_reads_the_new_columns(trellis: Trellis) -> None:
    t = trellis
    pack = t.post("/packs", {"name": "P"}, 201)["id"]
    text = (
        "id,question,expected_sources,answer_language,no_personal_data,planted_secrets,categories\n"
        'a,q,refunds#2 | fees,hi,yes,BLUE,"{""behaviour"": ""policy""}"\n'
        "b,q,,fr,,,\n"
        "c,q,x,,,,oops\n"
    )
    a, b, c = t.post(f"/packs/{pack}/upload?format=csv", content=text.encode())["results"]
    assert a["ok"] and a["categories"] == ["retrieval", "safety", "language"]
    assert "Devanagari" in " ".join(a["graded_on"]) and "sources" in a["warnings"][0]
    assert "answer_language" in b["problems"][0] and "JSON object" in c["problems"][0]


async def test_runs_from_before_points_keep_their_scores_and_can_be_compared(
    trellis: Trellis, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = trellis
    t.allow_groq()
    case = {"id": "o", "question": "q", "expected_answer": "a", "must_not_include": ["zzz"]}
    pack = t.add_pack(case)
    spec = {"target_id": t.add_target()["id"], "client_pack": {"pack_id": pack}, "judge": True}

    def old(case: ClientCase) -> list[GraderSpec]:
        from trellis_app.domain.client_cases import as_before_points

        return [GraderSpec.model_validate(s) for s in as_before_points(graders_for(case))]

    with monkeypatch.context() as m:
        m.setattr("trellis_app.domain.client_cases.graders_for", old)
        t.network.judge_reply = grade_points("any", reason="whole")
        before = await t.finished(**spec)
    [subject] = t.get(f"/runs/{before}/results")["subjects"]
    assert subject["not_split"] == 1 and subject["overall"]["failed"] == 1
    by = {c["category"]: c for c in subject["categories"]}
    assert counts(by) == {**dict.fromkeys(ALL, (0, 0, 0)), "policy": (1, 0, 0)}

    t.network.judge_reply = grade_points()
    after = await t.finished(**spec)  # the same dataset, now with a verdict for each point
    assert len(t.get(f"/packs/{pack}/versions")) == 2
    diff = t.get(f"/compare?before={before}&after={after}")
    assert [f["case_id"] for f in diff["fixed"]] == ["o"] and diff["cases_left_out"] == 0
    assert diff["graded_differently"]
    again = await t.finished(**spec)
    assert not t.get(f"/compare?before={after}&after={again}")["graded_differently"]


async def test_reports_have_the_categories(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda _: {"reply": "Refunds take 5 days."}
    run, _ = await result(t, FULL, judge=False)
    texts = {}
    for kind in ("html", "json"):
        made = t.post(f"/runs/{run}/reports", {"format": kind}, 201)
        texts[kind] = t.http.get(f"/api/v1/reports/{made['id']}/download").text
    page = texts["html"].split("What was checked")[1].split("</table>")[0]
    assert all(name.capitalize() in page for name in ALL)
    assert page.count("not checked (1)") == 3 and "no checks" not in page
    [subject] = json.loads(texts["json"])["results"]["subjects"]
    assert [c["category"] for c in subject["categories"]] == ALL


async def test_what_the_grader_says_about_a_point_is_cleaned_and_expires(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    secret = "gsk_" + "a1B2" * 12
    t.network.judge_reply = grade_points("agree", reason=f"it said {secret}")
    run, _ = await result(t, FULL)
    stored = json.dumps(t.get(f"/runs/{run}/cases"))
    assert "it said" in stored and secret not in stored
    before = t.get(f"/runs/{run}/results")
    t.clock.forward(days=31)
    await t.work()
    assert "it said" not in json.dumps(t.get(f"/runs/{run}/cases"))
    assert t.get(f"/runs/{run}/results") == before


async def test_a_missing_verdict_is_still_missing_after_answers_expire(trellis: Trellis) -> None:
    t = trellis
    t.allow_groq()
    t.network.judge_reply = lambda _: "no idea"
    t.network.answer = steps("Refunds take 5 days.", PASSAGE)
    run, found = await result(t, FULL)
    assert counts(found)["accuracy"] == (0, 0, 1)  # the word check passed, the meaning is open
    before = t.get(f"/runs/{run}/results")
    t.clock.forward(days=31)
    await t.work()
    assert t.get(f"/runs/{run}/results") == before
