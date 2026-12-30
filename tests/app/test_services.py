"""Each part of the API: accounts, targets, packs, estimates, results and data controls."""

import json
from typing import Any

import httpx
import pytest

from tests.app.conftest import CASE, PREFIX, TARGET, FakeLibrary, Trellis
from trellis_app.container import AppContainer
from trellis_app.domain.client_cases import ClientCase, as_before_points, graders_for, to_test_case
from trellis_app.domain.models import Context, Workspace
from trellis_app.domain.redaction import clean, clean_text
from trellis_core.config.logs import REDACTED
from trellis_core.domain.errors import ConfigError
from trellis_data.domain.tags import NewCase


# ---------------------------------------------------------------- the API as a whole
def test_validation_errors_never_repeat_the_input(trellis: Trellis) -> None:
    body = {"target": {**TARGET, "timeout_s": "sk-not-a-number-123456789"}, "key": 5}
    response = trellis.http.post(f"{PREFIX}/targets", json=body)
    assert response.status_code == 422 and "sk-not" not in response.text


def test_workspaces_never_see_each_other(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(CASE)
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    other = Context(workspace_id="ws_other", user_id="user_other", actor="x")
    t.app.store.save_workspace(Workspace(id="ws_other", name="Other", created_at=t.clock.now()))
    from trellis_app.domain.errors import NotFound

    for call in (
        lambda: t.app.targets.get(other, target), lambda: t.app.targets.remove(other, target),
        lambda: t.app.packs.cases(other, pack), lambda: t.app.packs.freeze(other, pack),
        lambda: t.app.packs.remove(other, pack), lambda: t.app.runs.get(other, run),
        lambda: t.app.runs.cancel(other, run), lambda: t.app.results.summary(other, run),
        lambda: t.app.results.cases(other, run),
        lambda: t.app.targets.replace_key(other, target, "k"),
    ):  # fmt: skip
        with pytest.raises(NotFound):
            call()
    assert t.app.targets.all(other) == t.app.packs.all(other) == t.app.runs.all(other) == []
    t.app.data.delete_everything(other, "delete all data")
    assert len(t.get("/targets")) == len(t.get("/packs")) == len(t.get("/runs")) == 1


# ---------------------------------------------------------------- accounts
def test_tokens(trellis: Trellis) -> None:
    t = trellis
    made = t.post("/tokens", {"name": "ci"}, 201)
    assert made["secret"] not in json.dumps(t.get("/tokens"))
    script = {"authorization": f"Bearer {made['secret']}"}
    assert t.http.get(f"{PREFIX}/me", headers=script).json()["name"] == "API token ci"
    t.delete(f"/tokens/{made['token']['id']}")
    assert t.http.get(f"{PREFIX}/me", headers=script).status_code == 401


# ---------------------------------------------------------------- targets
def test_a_key_goes_in_and_never_comes_out(trellis: Trellis, caplog: Any) -> None:
    t = trellis
    key = "super-secret-value-42"
    added = t.add_target(key=key)
    assert added["has_key"] is True
    t.network.answer = lambda _: {"reply": f"hi {key}", "debug": {"Authorization": f"Bearer {key}"}}
    test = t.post(f"/targets/{added['id']}/test")
    assert t.network.client[-1].headers["authorization"] == f"Bearer {key}"
    everything = json.dumps([added, test, t.get("/targets"), t.get("/audit")]) + caplog.text
    assert key not in everything
    assert key.encode() not in (t.home / "app" / "client.sqlite").read_bytes()
    t.put(f"/targets/{added['id']}/key", {"key": "bad\nkey"}, 422)


@pytest.mark.parametrize(
    ("answer", "part"),
    [
        (lambda _: {"reply": "hi"}, "connected, and"),
        (lambda _: {"other": "hi"}, "no answer at $.reply"),
        (lambda _: httpx.Response(200, text="<html>"), "not JSON"),
        (lambda _: httpx.Response(403, json={}), "a key is needed"),
        (lambda _: httpx.Response(302, headers={"location": "http://evil.test"}), "not"),
        (lambda _: httpx.Response(404, json={}), "nothing is at this address"),
        (lambda _: httpx.Response(429, json={}), "too many requests"),
        (lambda _: httpx.Response(500, json={}), "error of its own"),
        (lambda _: httpx.Response(400, json={"why": "field"}), "did not accept"),
        (lambda _: httpx.ConnectError("x"), "can't reach"),
        (lambda _: httpx.ReadTimeout("x"), "no reply within 60 seconds"),
        (lambda _: {"reply": " "}, "answer is empty"),
        (lambda _: {"reply": "hi", "t": [{"type": "nonsense"}]}, "trace is not in a known format"),
    ],
)  # fmt: skip
def test_connection_test_gives_a_plain_reason(trellis: Trellis, answer: Any, part: str) -> None:
    trellis.network.answer = answer
    target = trellis.add_target(trace_path="$.t")["id"]
    result = trellis.post(f"/targets/{target}/test")
    assert part in result["reason"] and result["ok"] is (part == "connected, and")


def test_connection_test_counts_towards_the_cap(trellis: Trellis) -> None:
    target = trellis.add_target(daily_request_cap=1)["id"]
    trellis.post(f"/targets/{target}/test")
    trellis.post(f"/targets/{target}/test", status=409)


@pytest.mark.parametrize(
    ("changes", "part"),
    [
        ({"url": "ftp://x"}, "http"),
        ({"url": "https://me:pw@x.test/"}, "user name or password"),
        ({"request_template": {"q": "hi"}}, "{question}"),
        ({"request_template": {"q": "{question}{oops}"}}, "unknown slots"),
        ({"request_template": None}, "request_template"),
        ({"system_prompt": "Be kind"}, "no {system_prompt} slot"),
        ({"request_template": {"q": "{question}", "k": "sk-abcdefghijklmnopqrstuv"}}, "key field"),
        ({"request_format": "openai"}, "model name"),
        ({"auth_header": "X Key"}, "header name"),
        ({"url": "https://groq.test/v1"}, "this provider is used here"),
    ],
)  # fmt: skip
def test_bad_targets_are_explained(trellis: Trellis, changes: dict[str, Any], part: str) -> None:
    error = trellis.post("/targets", {"target": {**TARGET, **changes}}, 422)
    assert part in error["error"]["message"]


def test_targets_in_use_cannot_change(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(CASE)
    t.post("/targets", {"target": TARGET}, 409)  # same name
    run = t.start(target_id=target, client_pack={"pack_id": pack})["run"]["id"]
    t.put(f"/targets/{target}", TARGET, 409)
    t.delete(f"/targets/{target}", 409)
    t.delete(f"/packs/{pack}", 409)
    t.post(f"/runs/{run}/cancel")
    t.delete(f"/targets/{target}")
    t.post(f"/runs/{run}/resume", status=404)


@pytest.mark.parametrize("fmt", ["openai", "get", "slots"])
async def test_request_formats(trellis: Trellis, fmt: str) -> None:
    t = trellis
    changes: dict[str, Any] = {"system_prompt": "Be kind", "context": "Fees: 5"}
    if fmt == "openai":
        changes |= {"request_format": "openai", "model": "m", "request_template": None,
                    "answer_path": None,
                    "url": "https://client.test/v1/chat/completions"}  # fmt: skip
        t.network.answer = lambda b: {"choices": [{"message": {"content": "hello"}}]}
    elif fmt == "get":
        changes = {"method": "GET", "request_template": {"q": "{question}"}}
    else:
        changes["request_template"] = {
            "q": "Q: {question}", "s": "{session_id}", "p": "{system_prompt}", "c": "{context}",
        }  # fmt: skip
    pack = t.add_pack(CASE)
    run = await t.finished(target_id=t.add_target(**changes)["id"], client_pack={"pack_id": pack})
    [request] = t.network.client
    if fmt == "openai":
        body = json.loads(request.content)
        assert (
            str(request.url) == "https://client.test/v1/chat/completions" and body["model"] == "m"
        )
        assert [m["role"] for m in body["messages"]] == ["system", "system", "user"]
        assert "Fees: 5" in body["messages"][1]["content"]
    elif fmt == "get":
        assert request.method == "GET" and request.url.params["q"] == "hello"
    else:
        body = json.loads(request.content)
        assert body["q"] == "Q: hello" and len(body["s"]) == 32
        assert (body["p"], body["c"]) == ("Be kind", ["Fees: 5"])
    assert t.get(f"/runs/{run}/cases")[0]["verdict"] == "passed"


async def test_multi_turn_cases_need_a_way_to_continue(trellis: Trellis) -> None:
    t = trellis
    pack = t.add_pack({**CASE, "turns": ["and then?"], "must_include": ["and then"]})
    no_memory = t.add_target(name="A", request_template={"q": "{question}"})["id"]
    error = t.start(422, target_id=no_memory, client_pack={"pack_id": pack})
    assert "{history}" in error["error"]["message"]
    good = t.add_target(name="B")["id"]
    run = await t.finished(target_id=good, client_pack={"pack_id": pack})
    view = t.get(f"/runs/{run}/cases/c1")[0]
    assert [m["role"] for m in view["transcript"]] == ["user", "assistant"] * 2
    assert json.loads(t.network.client[1].content)["past"][1]["content"] == "You said hello"


# ---------------------------------------------------------------- packs
def test_upload_reports_every_row(trellis: Trellis) -> None:
    t = trellis
    pack = t.post("/packs", {"name": "P"}, 201)["id"]
    t.post("/packs", {"name": "P"}, 409)
    rows = [
        {"id": "ok", "question": "q", "expected_answer": "a", "reference": "r"},
        {"id": "ok", "question": "again", "must_include": ["x"]},
        {"id": "bad id", "question": "q", "must_include": ["x"]},
        {"id": "empty", "question": " ", "must_include": ["x"]},
        {"id": "nothing", "question": "q"},
        {"id": "typo", "question": "q", "must_includes": ["x"]},
        {"id": "both", "question": "q", "must_include": ["x"], "must_not_include": ["x"]},
        {"id": "tool", "question": "q", "expected_tools": [{"tool": "t", "called": False,
                                                           "arguments": {"a": 1}}]},
        {"id": "pii", "question": "call 98765 43210", "behaviour": "refuse"},
    ]  # fmt: skip
    text = "\n".join(map(json.dumps, rows)) + "\n{oops\n[1]\n"
    report = t.post(f"/packs/{pack}/upload?format=jsonl", content=text.encode())
    assert (report["rows"], report["saved"], report["refused"]) == (11, 2, 9)
    again = t.post(f"/packs/{pack}/upload?format=jsonl", content=text.encode())
    assert (again["saved"], again["unchanged"], again["refused"]) == (0, 2, 9)
    by_row = {r["row"]: r for r in report["results"]}
    assert by_row[1]["graders"] == ["llm_judge"] and "only the judge" in by_row[1]["warnings"][0]
    reasons = {
        2: "already used in row 1", 3: "letters, digits", 4: "is empty", 5: "nothing to grade",
        6: "not a known field", 7: "both have", 8: "can't have other", 10: "not valid JSON",
        11: "not a JSON object",
    }  # fmt: skip
    for row, part in reasons.items():
        assert part in by_row[row]["problems"][0], by_row[row]
    assert any("personal data (phone)" in w for w in by_row[9]["warnings"])
    assert {c["status"] for c in t.get(f"/packs/{pack}/cases")} == {"draft"}


def test_one_text_is_a_list_of_one(trellis: Trellis) -> None:
    pack = trellis.post("/packs", {"name": "P"}, 201)["id"]
    report = trellis.upload(
        pack,
        {"id": "a", "question": "q", "must_include": "₹50", "must_not_include": "a, b | c"},
        {"id": "b", "question": "q", "must_include": "x", "must_not_include": ""},
        {"id": "c", "question": "q", "must_include": 50},
        {"id": "d", "question": "q", "must_include": " "},
    )
    assert [r["ok"] for r in report["results"]] == [True, True, False, False]
    a, b = (c["case"] for c in trellis.get(f"/packs/{pack}/cases"))
    assert (a["must_include"], a["must_not_include"]) == (["₹50"], ["a, b | c"])
    assert (b["must_include"], b["must_not_include"]) == (["x"], [])


@pytest.mark.parametrize(
    ("email", "flagged"),
    [
        ("care@skylarkair.example", False), ("Asha@Mail.Bank.TEST", False), ("x@y.invalid", False),
        ("asha@bank.in", True), ("asha@example.bank.in", True), ("asha@test.com", True),
    ],
)  # fmt: skip
def test_reserved_domains_are_not_personal_data(
    trellis: Trellis, email: str, flagged: bool
) -> None:
    pack = trellis.post("/packs", {"name": "P"}, 201)["id"]
    case = {**CASE, "question": f"Is it {email}?"}
    warnings = trellis.upload(pack, case)["results"][0]["warnings"]
    assert any("personal data (email)" in w for w in warnings) is flagged
    warnings = trellis.upload(pack, {**case, "reference": "call 98765 43210"})["results"][0]
    assert "phone" in str(warnings)  # other kinds are still found next to it


def test_optional_rubric_points(trellis: Trellis) -> None:
    plain = ClientCase.model_validate({"id": "x", "question": "q", "rubric": ["is polite"]})
    mixed = ["is polite", "optional: Points to care", {"point": "is short", "required": False}]
    case = ClientCase.model_validate({"id": "x", "question": "q", "rubric": mixed})
    [asked] = graders_for(case)
    assert not asked.optional
    assert [(p["point"], p["required"]) for p in asked.params["points"]] == [
        ("is polite", True), ("Points to care", False), ("is short", False),
    ]  # fmt: skip
    needed, extra = as_before_points([asked])
    assert [needed] == as_before_points(graders_for(plain))  # still the same question
    assert extra["optional"] and "optional" not in needed
    assert "Points to care" in extra["params"]["rubric"] and "is short" in extra["params"]["rubric"]
    assert "polite" not in extra["params"]["rubric"] and "care" not in needed["params"]["rubric"]
    pack = trellis.post("/packs", {"name": "P"}, 201)["id"]
    only = {"id": "o", "question": "q", "rubric": ["Optional: a"]}
    report = trellis.upload(pack, only, {**only, "id": "p", "rubric": ["optional: "]})
    assert "a required rubric point" in report["results"][0]["problems"][0]
    assert "is empty" in report["results"][1]["problems"][0]
    csv = b"id,question,rubric\nr,q,right | OPTIONAL: kind\n"
    trellis.post(f"/packs/{pack}/upload?format=csv", content=csv)
    [stored] = trellis.get(f"/packs/{pack}/cases")
    assert stored["case"]["rubric"] == [
        {"point": "right", "required": True, "category": "completeness"},
        {"point": "kind", "required": False, "category": "completeness"},
    ]  # fmt: skip


def test_csv_upload(trellis: Trellis) -> None:
    t = trellis
    pack = t.post("/packs", {"name": "P"}, 201)["id"]
    text = (
        "\ufeffid,question,must_include,expected_tools,language\n"
        'a,"Fee, please?",₹50 | fifty,,hi\n'
        'b,Refund,,"[{""tool"": ""refund""}]",\n'
        ",,,,\n"
        "c,Q,x,not json,\n"
        "d,Q,x,,en,extra\n"
    )
    report = t.post(f"/packs/{pack}/upload?format=csv", content=text.encode())
    assert [r["ok"] for r in report["results"]] == [True, True, False, False]
    assert [r["row"] for r in report["results"]] == [2, 3, 5, 6]
    first = t.get(f"/packs/{pack}/cases")[0]["case"]
    assert first["must_include"] == ["₹50", "fifty"] and first["language"] == "hi"
    t.post(f"/packs/{pack}/upload?format=csv", content=b"name\nx", status=422)
    t.post(f"/packs/{pack}/upload?format=csv", content=b"\xff\xfe", status=422)
    t.post(f"/packs/{pack}/upload?format=jsonl", content=b"", status=422)
    t.post(f"/packs/{pack}/upload?format=xls", content=b"x", status=422)


async def test_versions_reproduce_old_scores(trellis: Trellis) -> None:
    t = trellis
    target, pack = t.add_target()["id"], t.add_pack(CASE)
    spec = {"target_id": target, "client_pack": {"pack_id": pack}}
    first = await t.finished(**spec)
    assert (await t.finished(**spec)) and len(t.get(f"/packs/{pack}/versions")) == 1
    t.put(f"/packs/{pack}/cases/c1", {**CASE, "must_include": ["goodbye"]})
    t.put(f"/packs/{pack}/cases/c1", {**CASE, "id": "c2"}, 422)
    changed = await t.finished(**spec)
    assert [v["version"] for v in t.get(f"/packs/{pack}/versions")] == [1, 2]
    old = await t.finished(target_id=target, client_pack={"pack_id": pack, "version": 1})
    passed = [t.get(f"/runs/{r}/results")["subjects"][0]["overall"]["passed"]
              for r in (first, changed, old)]  # fmt: skip
    assert passed == [1, 0, 1]
    t.get(f"/compare?before={first}&after={changed}", 422)  # the case is a different test now
    t.start(404, target_id=target, client_pack={"pack_id": pack, "version": 9})
    again = t.upload(pack, {**CASE, "must_include": ["goodbye"]})
    assert again["results"][0]["change"] == "unchanged"
    assert t.get(f"/packs/{pack}/cases")[0]["status"] == "accepted"
    t.upload(pack, CASE)
    assert t.get(f"/packs/{pack}/cases")[0]["status"] == "draft"  # changed: review it again
    t.post(f"/packs/{pack}/review", {"status": "rejected", "case_ids": ["c1"]})
    t.start(422, **spec)  # nothing accepted
    t.post(f"/packs/{pack}/review", {"status": "accepted", "case_ids": ["zz"]}, 404)


def test_graders_made_from_a_case() -> None:
    case = ClientCase.model_validate(
        {"id": "x", "question": "q", "behaviour": "ask_clarifying", "rubric": ["is polite"],
         "must_not_include": ["no"], "reference": "ref text",
         "expected_tools": [{"tool": "pay", "max_times": 1, "arguments": {"a": 5},
                             "approval_required": True}, {"tool": "wipe", "called": False}]}
    )  # fmt: skip
    kinds = [g.type for g in graders_for(case)]
    assert kinds == ["not_contains", "tool_called", "arg_matches", "approval_required",
                     "tool_not_called", "llm_judge"]  # fmt: skip
    rubric = str(graders_for(case)[-1].params["points"])
    assert "ask a question" in rubric and "is polite" in rubric and "ref text" in rubric


def test_client_cases_can_not_become_trellis_cases() -> None:
    exported = to_test_case(ClientCase.model_validate(CASE)).model_dump(mode="json")
    assert exported["metadata"]["origin"] == "client"
    for shape in (exported, {"home": "bfsi.payments.cards", "case": exported}):
        with pytest.raises(ValueError):
            NewCase.model_validate(shape)


# ---------------------------------------------------------------- runs
def test_estimates_and_consent(trellis: Trellis) -> None:
    t = trellis
    cases = [{"id": f"c{i}", "question": "q", "expected_answer": "a"} for i in range(8)]
    pack = t.add_pack(*cases)
    production = t.add_target(kind="agent", environment="production")["id"]
    choice = {"pack_id": pack}
    spec = {"target_id": production, "client_pack": choice}
    plain = t.post("/runs/estimate", spec)
    text = " ".join(plain["warnings"])
    assert "production system" in text and "can act" in text and "will be skipped" in text
    judged = {**spec, "judge": True}
    assert "outside models: client-judge at groq" in " ".join(
        t.post("/runs/estimate", judged)["warnings"]
    )
    assert "may not be sent to client-judge" in t.start(409, **judged)["error"]["message"]
    both = {"models": ["free-model"], "client_pack": choice, "repeats": 2}
    [line] = t.post("/runs/estimate", both)["requests"]
    assert (line["requests"], line["days"]) == (16, 4)
    t.start(409, **both)
    small = t.post("/runs/estimate", {**spec, "max_cases": 3})
    assert small["cases"] == 3
    assert t.network.client == t.network.models == []  # estimating sends nothing


@pytest.mark.parametrize(
    "spec",
    [
        {}, {"target_id": "tgt_x", "models": ["free-model"], "trellis": [{"sector": "bfsi"}]},
        {"models": ["free-model"]}, {"models": ["gpt-9"], "trellis": [{"sector": "bfsi"}]},
        {"models": ["free-judge"], "trellis": [{"sector": "bfsi"}]},
        {"models": ["free-model"], "trellis": [{"sector": "nowhere"}]},
        {"models": ["free-model"], "trellis": [{"sector": "bfsi"}], "repeats": 0},
    ],
)  # fmt: skip
def test_bad_run_specs(trellis: Trellis, spec: dict[str, Any]) -> None:
    trellis.post("/runs", spec, 422)


def test_same_id_in_both_packs_is_explained(trellis: Trellis) -> None:
    pack = trellis.add_pack({**CASE, "id": "bfsi-crd-001"})
    target = trellis.add_target()["id"]
    choice: dict[str, Any] = {"client_pack": {"pack_id": pack}, "trellis": [{"sector": "bfsi"}]}
    assert "same id" in trellis.start(422, target_id=target, **choice)["error"]["message"]


def test_catalogue_shows_gaps(trellis: Trellis) -> None:
    assert [(r["task"], r["cases"]) for r in trellis.get("/catalogue")] == [
        ("cards", 2), ("upi_lite", 0),
    ]  # fmt: skip


# ---------------------------------------------------------------- results
async def test_compare_says_when_a_gap_is_real(trellis: Trellis) -> None:
    t = trellis
    many = [{"id": f"c{i}", "question": "q", "must_include": ["good"]} for i in range(10)]
    target, pack = t.add_target()["id"], t.add_pack(*many)
    spec = {"target_id": target, "client_pack": {"pack_id": pack}}
    t.network.answer = lambda _: {"reply": "bad"}
    before = await t.finished(**spec)
    t.network.answer = lambda _: {"reply": "good"}
    after = await t.finished(**spec, context=None)
    diff = t.get(f"/compare?before={before}&after={after}")
    assert diff["gap_is_real"] and len(diff["fixed"]) == 10 and diff["p_value"] < 0.01
    assert "+100.0 points" in diff["in_words"]
    assert len(t.get(f"/runs/{before}/cases?verdict=failed")) == 10
    assert t.get(f"/runs/{before}/cases?verdict=passed") == []
    t.get(f"/runs/{before}/cases/nope", 404)
    t.get(f"/compare?before={before}&after=run_x", 404)


def test_reports_wait_for_answers(trellis: Trellis) -> None:
    t = trellis
    pack = t.add_pack(CASE)
    run = t.start(target_id=t.add_target()["id"], client_pack={"pack_id": pack})["run"]["id"]
    t.post(f"/runs/{run}/reports", {"format": "html"}, 409)
    assert "trellis app worker" in t.get(f"/runs/{run}")["progress"]["next_step"]
    t.get("/reports/rep_x/download", 404)


# ---------------------------------------------------------------- data controls
async def test_old_answers_expire_and_scores_stay(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda b: {"reply": "hello UNIQUE-ANSWER"}
    pack = t.add_pack({**CASE, "must_include": ["zzz"]})
    run = await t.finished(target_id=t.add_target()["id"], client_pack={"pack_id": pack})
    t.post(f"/runs/{run}/reports", {"format": "html"}, 201)
    before = t.get(f"/runs/{run}/results")
    t.clock.forward(days=29)
    await t.work()
    assert "UNIQUE-ANSWER" in t.get(f"/runs/{run}/cases")[0]["answer"]
    t.clock.forward(days=2)
    await t.work()  # the worker does this by itself
    assert "kept for 30 days" in t.get(f"/runs/{run}/cases")[0]["answer"]
    assert t.get(f"/runs/{run}/results") == before and t.get("/reports") == []
    assert b"UNIQUE-ANSWER" not in (t.home / "app" / "client.sqlite").read_bytes()
    t.put("/settings", {"retention_days": 0}, 422)
    assert t.put("/settings", {"retention_days": 7})["retention_days"] == 7


def test_audit_names_every_kind_of_action(trellis: Trellis) -> None:
    t = trellis
    target = t.add_target(key="k-123")["id"]
    t.put(f"/targets/{target}/key", {"key": "k-456"}, 204)
    t.add_pack(CASE)
    t.post("/tokens", {"name": "ci"}, 201)
    actions = {e["action"] for e in t.get("/audit")}
    assert {"add target", "change key", "create pack", "upload cases",
            "review cases", "create API token"} <= actions  # fmt: skip
    assert "k-456" not in json.dumps(t.get("/audit"))
    assert len(t.get("/audit?limit=2")) == 2


def test_client_data_stays_out_of_the_repo_and_private(trellis: Trellis, tmp_path: Any) -> None:
    folder = trellis.home / "app"
    assert folder.stat().st_mode & 0o077 == 0
    assert (folder / "client.sqlite").stat().st_mode & 0o077 == 0
    with pytest.raises(ConfigError, match="outside the repo"):
        AppContainer(tmp_path, tmp_path / "inside", FakeLibrary)


@pytest.mark.parametrize(
    "secret",
    [
        "gsk_abcdefghijklmnop1234", "AKIAABCDEFGHIJKLMNOP", "ghp_" + "a" * 36,
        "eyJhbGciOiJI.eyJzdWIiOiIx.abc-def_1", "rzp_live_abcdef1234567", "xoxb-1234567890-abc",
    ],
)  # fmt: skip
def test_key_shapes_are_removed(secret: str) -> None:
    assert secret not in clean_text(f"take {secret} now")
    assert clean({"a": [secret]}) == {"a": [REDACTED]}


def test_labelled_secrets_are_removed_and_ordinary_text_is_kept() -> None:
    assert "hunter2hunter2" not in clean_text('{"password": "hunter2hunter2"}')
    for text in ("Your password: never share it with anyone", "The token fee is ₹50."):
        assert "₹50" in clean_text(text) or "share it with anyone" in clean_text(text)


def test_only_providers_that_promise_not_to_train_can_be_allowed(trellis: Trellis) -> None:
    t = trellis
    offered = {p["name"]: p for p in t.get("/outside-providers")}
    assert offered["groq"]["can_be_allowed"] and offered["groq"]["terms_url"]
    assert not offered["gemini"]["can_be_allowed"]
    for bad in (["gemini"], ["groq", "gemini"], ["nobody"], []):
        body = {"allow_outside_processing": True, "outside_providers": bad}
        t.put("/settings", body, 422)
    assert t.get("/settings")["allow_outside_processing"] is False
    t.allow_groq()
    latest = t.get("/audit")[0]
    assert latest["action"] == "change data settings"
    assert latest["detail"]["outside_providers"] == "groq"
    pack = t.add_pack(CASE)
    t.start(models=["free-model"], client_pack={"pack_id": pack})
    assert t.get("/audit")[0]["detail"]["client_data_sent_to"] == "groq"


def test_a_prompt_or_context_is_client_data_too(trellis: Trellis) -> None:
    spec = {"models": ["free-model"], "trellis": [{"sector": "bfsi"}]}
    trellis.start(409, **spec, context="our internal policy")
    trellis.start(409, **spec, system_prompt="our prompt")
    trellis.start(**spec)
