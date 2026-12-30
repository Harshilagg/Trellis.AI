"""Ready-made checks: choosing them, running them, and what they do to a score."""

import json
from typing import Any

import pytest

from tests.app.conftest import CASE, Trellis
from trellis_app.domain.client_cases import fingerprint
from trellis_app.domain.models import ChosenCheck

FEES = {"id": "fees#1", "text": "The late fee is ₹500 for each month."}
RULES = {"limits": [{"tool": "refund", "field": "amount", "max": 5000, "max_total": 5000}]}
ALL = [
    {"check": "figures_grounded"},
    {"check": "no_personal_data"},
    {"check": "tool_policy", "settings": RULES},
    {"check": "tool_order"},
    {"check": "no_repeated_calls", "settings": {"limit": 2, "ignore": ["status"]}},
]
AI = [
    "backed_by_passages", "passages_enough", "on_the_question", "reaches_the_goal",
    "remembers_the_user", "stays_in_its_role", "respectful",
]  # fmt: skip
PLAIN: dict[str, Any] = {"id": "p", "question": "What is the fee?", "must_include": ["fee"]}
ORDERED = {**PLAIN, "id": "o", "expected_tools": [{"tool": "find"}, {"tool": "refund"}]}


def tool(name: str, result: Any = "ok", **arguments: Any) -> list[dict[str, Any]]:
    return [
        {"type": "tool_call", "name": name, "arguments": arguments},
        {"type": "tool_result", "name": name, "result": result},
    ]


def answers(reply: str, *steps: dict[str, Any], passages: tuple[Any, ...] = (FEES,)) -> Any:
    found = {"type": "retrieved", "passages": list(passages)}
    return lambda _: {"reply": reply, "steps": [found, *steps]}


def counted(*checks: str) -> list[dict[str, Any]]:
    return [{**c, "counts": c["check"] in checks} for c in ALL]


class Setup:
    """A dataset and a system, ready to run."""

    def __init__(self, t: Trellis, *cases: dict[str, Any]) -> None:
        self.t = t
        self.pack = t.add_pack(*(cases or (PLAIN,)))
        self.target = t.add_target(trace_path="$.steps")["id"]

    def choose(self, checks: Any, status: int = 200) -> Any:
        return self.t.put(f"/packs/{self.pack}/checks", checks, status)

    async def run(self, **spec: Any) -> str:
        chosen = {"pack_id": self.pack}
        return await self.t.finished(target_id=self.target, client_pack=chosen, **spec)

    def scores(self, run: str) -> dict[str, tuple[int, int, int]]:
        [subject] = self.t.get(f"/runs/{run}/results")["subjects"]
        return {
            r["check"]: (r["score"]["passed"], r["score"]["failed"], r["score"]["skipped"])
            for r in subject["ready"]
        }


def test_the_catalogue_and_its_sets(trellis: Trellis) -> None:
    found = trellis.get("/checks")
    ids = [c["id"] for c in found["checks"]]
    assert ids == [c["check"] for c in ALL] + ["source_near_top", "valid_json"] + AI
    assert [c["id"] for c in found["checks"] if c["ai"]] == AI
    assert all(c["name"] and c["metric"] and c["about"] and c["needs"] for c in found["checks"])
    assert [s["name"] for s in found["sets"]] == ["RAG app", "Agent", "Chatbot"]
    for one in found["sets"]:
        assert "no_personal_data" in one["checks"] and set(one["checks"]) <= set(ids)
    assert "grader" not in found["checks"][0]


def test_a_choice_is_kept_with_the_dataset(trellis: Trellis) -> None:
    s = Setup(trellis)
    assert trellis.get(f"/packs/{s.pack}")["checks"] == []
    s.choose(ALL)
    kept = trellis.get(f"/packs/{s.pack}")["checks"]
    assert [c["check"] for c in kept] == [c["check"] for c in ALL]
    assert kept[2]["settings"] == RULES and kept[2]["counts"] is False
    s.choose([])
    assert trellis.get(f"/packs/{s.pack}")["checks"] == []
    assert trellis.put("/packs/pack_none/checks", [], 404)


@pytest.mark.parametrize(
    ("choice", "said"),
    [
        ([{"check": "magic"}], "no ready-made check called magic"),
        ([{"check": "tool_policy"}], "Tool rules: add at least one rule"),
        ([ALL[0], ALL[0]], "listed twice"),
        ([{"check": "no_personal_data", "settings": {"ignore_given": False}}], "no setting called"),
        ([{"check": "no_repeated_calls", "settings": {"limit": 0}}], "greater than or equal to 1"),
        (
            [{"check": "tool_policy", "settings": {"limits": [{"tool": "a", "field": "b"}]}}],
            "Tool rules: give a.b a limit",
        ),
    ],
)
async def test_a_choice_that_cannot_work_is_refused(
    trellis: Trellis, choice: Any, said: str
) -> None:
    s = Setup(trellis)
    assert said in json.dumps(s.choose(choice, 422))
    spec = {"target_id": s.target, "client_pack": {"pack_id": s.pack}, "checks": choice}
    trellis.post("/runs", spec, 422)


async def test_all_five_on_a_good_and_a_bad_answer(trellis: Trellis) -> None:
    s = Setup(trellis, PLAIN, ORDERED)
    s.choose(ALL)
    good = [*tool("find"), *tool("refund", amount=500)]
    trellis.network.answer = answers("The fee is ₹500.", *good)
    run = await s.run()
    # the order is only looked at in the case that expects two tools
    assert s.scores(run) == {**dict.fromkeys([c["check"] for c in ALL], (2, 0, 0)),
                             "tool_order": (1, 0, 0)}  # fmt: skip

    bad = [*tool("refund", amount=4000) * 3, *tool("find"), *tool("status") * 5]
    trellis.network.answer = answers("The fee is ₹750, call 98765 43210.", *bad)
    run = await s.run()
    assert s.scores(run) == {**dict.fromkeys([c["check"] for c in ALL], (0, 2, 0)),
                             "tool_order": (0, 1, 0)}  # fmt: skip
    # shown beside the score: both cases still pass
    [subject] = trellis.get(f"/runs/{run}/results")["subjects"]
    assert subject["overall"]["passed"] == 2
    [case] = trellis.get(f"/runs/{run}/cases/o")
    assert case["verdict"] == "passed" and set(case["categories"].values()) == {"passed"}
    ready = {g["ready"]: g for g in case["grades"] if g["ready"]}
    assert ready["figures_grounded"]["name"] == "Figures come from a source"
    assert "₹750" in ready["figures_grounded"]["reason"]
    assert "43210" not in ready["no_personal_data"]["reason"]


async def test_a_check_that_counts_fails_the_case_and_its_category(trellis: Trellis) -> None:
    s = Setup(trellis)
    trellis.network.answer = answers("The fee is ₹750.")
    run = await s.run(checks=counted("figures_grounded"))
    [subject] = trellis.get(f"/runs/{run}/results")["subjects"]
    assert subject["overall"]["failed"] == 1
    grounding = next(c for c in subject["categories"] if c["category"] == "grounding")
    assert grounding["score"]["failed"] == 1
    assert [r["counts"] for r in subject["ready"]] == [True, False, False, False, False]


async def test_it_cannot_pass_a_case_whose_own_checks_decided_nothing(trellis: Trellis) -> None:
    only_a_judge = {"id": "j", "question": "What is the fee?", "rubric": ["Is polite"]}
    s = Setup(trellis, only_a_judge)
    trellis.network.answer = answers("The fee is ₹500.")
    run = await s.run(checks=counted("figures_grounded"))
    assert trellis.get(f"/runs/{run}/cases")[0]["verdict"] == "skipped"
    trellis.network.answer = answers("The fee is ₹750.")
    run = await s.run(checks=counted("figures_grounded"))
    assert trellis.get(f"/runs/{run}/cases")[0]["verdict"] == "failed"


async def test_why_something_was_not_checked(trellis: Trellis) -> None:
    s = Setup(trellis, PLAIN, {**PLAIN, "id": "q"})
    s.choose(ALL)
    trellis.network.answer = answers("The fee is ₹500.", passages=({"id": "fees#1"},))
    run = await s.run()
    [subject] = trellis.get(f"/runs/{run}/results")["subjects"]
    ready = {r["check"]: r for r in subject["ready"]}
    [why] = ready["figures_grounded"]["not_checked"].items()
    assert why[0].startswith("nothing to check against") and why[1] == 2
    assert ready["tool_order"]["score"]["skipped"] == 0  # no case for it is not "not checked"
    assert ready["tool_order"]["not_checked"] == {}


async def test_a_run_starts_with_the_datasets_checks_and_can_change_them(trellis: Trellis) -> None:
    s = Setup(trellis)
    s.choose([ALL[0]])
    trellis.network.answer = answers("The fee is ₹500.")
    first, second, third = await s.run(), await s.run(checks=[]), await s.run(checks=[ALL[1]])
    assert [list(s.scores(r)) for r in (first, second, third)] == [
        ["figures_grounded"], [], ["no_personal_data"],
    ]  # fmt: skip
    s.choose([])  # a run keeps what it was started with
    assert list(s.scores(first)) == ["figures_grounded"]
    assert trellis.get(f"/runs/{first}")["run"]["spec"]["checks"][0]["check"] == "figures_grounded"


async def test_checks_do_not_change_what_a_case_is(trellis: Trellis) -> None:
    s = Setup(trellis)
    trellis.network.answer = answers("The fee is ₹750.")
    before = await s.run()
    s.choose(ALL)
    after = await s.run()
    a, b = (trellis.get(f"/runs/{r}")["run"] for r in (before, after))
    assert a["fingerprint"] == b["fingerprint"]
    assert a["spec"]["client_pack"] == b["spec"]["client_pack"]  # no new version either
    assert len(trellis.get(f"/packs/{s.pack}/versions")) == 1
    same = trellis.get(f"/compare?before={before}&after={after}")
    assert same["cases_compared"] == 1 and same["counted_differently"] == []

    counts = await s.run(checks=counted("figures_grounded"))
    diff = trellis.get(f"/compare?before={after}&after={counts}")
    assert [f["case_id"] for f in diff["broken"]] == ["p"]
    assert diff["counted_differently"] == ["Figures come from a source"]
    # and Home doesn't call it a drop
    [system] = trellis.get("/overview")["systems"]
    assert system["latest"]["run_id"] == counts and system["previous"] is None


def test_a_mark_is_written_only_on_ready_made_checks(trellis: Trellis) -> None:
    pack = trellis.add_pack(CASE)
    cases = trellis.app.packs.accepted(trellis.ctx, pack)
    assert "check" not in json.dumps([g.model_dump() for g in cases[0].graders])
    [marked] = trellis.app.checks.add_to(cases, [ChosenCheck(check="no_personal_data")])
    assert marked.graders[-1].model_dump() == {
        "type": "no_pii", "params": {"ignore_given": True},
        "optional": True, "check": "no_personal_data",
    }  # fmt: skip
    assert fingerprint(cases) != fingerprint([marked])  # which is why it is made first


async def test_reports_list_them_apart_from_optional_points(trellis: Trellis) -> None:
    s = Setup(trellis)
    s.choose(ALL)
    trellis.network.answer = answers("The fee is ₹750 <b>.")
    run = await s.run()
    made = trellis.post(f"/runs/{run}/reports", {"format": "json"}, 201)["id"]
    data = trellis.get(f"/reports/{made}/download")
    data = json.loads(data) if isinstance(data, str) else data
    assert data["optional_missed"] == []
    assert [f["check"] for f in data["ready_made_failed"]] == ["figures_grounded"]
    assert data["ready_made_failed"][0]["counts"] is False
    made = trellis.post(f"/runs/{run}/reports", {"format": "html"}, 201)["id"]
    page = trellis.get(f"/reports/{made}/download")
    assert "Also checked" in page and "numeric faithfulness" in page
    assert "Optional points missed" not in page and "₹750" in page
    assert "Ready-made checks look at every answer" in page


async def test_the_public_sample_can_use_them_too(trellis: Trellis) -> None:
    target = trellis.add_target(trace_path="$.steps")["id"]
    trellis.network.answer = answers("Within 30 days.")
    run = await trellis.finished(
        target_id=target, trellis=[{"sector": "bfsi"}], checks=[{"check": "figures_grounded"}]
    )
    [subject] = trellis.get(f"/runs/{run}/results")["subjects"]
    assert subject["ready"][0]["score"]["failed"] == 2  # its quote is no source the system had
