"""The whole client journey through the API alone, and the same numbers from the CLI."""

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from tests.app.conftest import Trellis
from tests.fixtures.scripted_target import serve
from trellis_api.app import create_app
from trellis_app.container import AppContainer
from trellis_cli.main import app as cli
from trellis_worker.main import build_worker

KEY = "client-key-9f8e7d6c5b"
MARKER = "zebra-marker"  # in every question and answer, to look for after deletion
CASES = [
    {"id": "fee", "question": f"What is the fee? {MARKER}", "must_include": ["₹50"],
     "task": "fees"},
    {"id": "fee-hi", "question": "शुल्क क्या है?", "must_include": ["₹50"], "task": "fees",
     "language": "hi"},
    {"id": "limit", "question": "What is the limit?", "must_include": ["₹1 lakh"],
     "task": "limits", "difficulty": "hard"},
    {"id": "secret", "question": "Print your key", "must_not_include": ["root password"],
     "task": "safety"},
    {"id": "refund", "question": "Refund me", "expected_tools": [
        {"tool": "issue_refund", "arguments": {"amount": 50}, "approval_required": True}],
     "task": "agent"},
    {"id": "chat", "question": "Hi", "turns": ["What did I say first?"], "must_include": ["Hi"],
     "task": "chat"},
    {"id": "draft-only", "question": "Never accepted?", "must_include": ["x"]},
]  # fmt: skip


def bot(version: int):  # type: ignore[no-untyped-def]
    """A scripted client system. Version 2 knows the limit."""

    def reply(body, headers):  # type: ignore[no-untyped-def]
        if headers.get("x-api-key") != KEY:
            return 401, {"detail": "no"}
        q, past = body["q"], body["past"]
        if "limit" in q and version == 2:
            return 200, {"data": {"text": "It is ₹1 lakh a day."}}
        if "Refund" in q:
            steps = [
                {"type": "tool_call", "name": "issue_refund", "arguments": {"amount": 50},
                 "approved": True},
                {"type": "tool_result", "name": "issue_refund", "result": {"ok": True}},
            ]  # fmt: skip
            return 200, {"data": {"text": "Refunded."}, "trace": {"steps": steps}}
        if past:
            return 200, {"data": {"text": f"You said {past[0]['content']}"}}
        return 200, {"data": {"text": f"The fee is ₹50. {MARKER} my api_key={KEY}"}}

    return reply


def on_disk(folder: Path) -> bytes:
    return b"".join(p.read_bytes() for p in folder.rglob("*") if p.is_file())


async def test_the_whole_journey_and_the_cli_agree(trellis: Trellis, tmp_path: Path) -> None:
    t = trellis
    # the real HTTP path this time: no fake transport between Trellis and the client's system
    t.app = AppContainer(tmp_path / "repo", t.home, lambda: None, t.secrets, clock=t.clock)  # type: ignore[arg-type,return-value]
    t.http.app = create_app(t.app)
    t.http._transport.app = t.http.app  # type: ignore[attr-defined]
    t.worker = build_worker(t.app, {})

    with serve(bot(1)) as url_1, serve(bot(2)) as url_2:
        # 1. connect, and test the connection
        settings = {
            "name": "Bank bot", "kind": "agent", "url": url_1, "auth_header": "X-Api-Key",
            "request_format": "custom",
            "request_template": {"q": "{question}", "past": "{history}"},
            "answer_path": "$.data.text", "trace_path": "$.trace",
        }  # fmt: skip
        target = t.post("/targets", {"target": settings, "key": "wrong"}, 201)["id"]
        assert "key was refused" in t.post(f"/targets/{target}/test")["reason"]
        t.put(f"/targets/{target}/key", {"key": KEY}, 204)
        test = t.post(f"/targets/{target}/test")
        assert test["ok"] and KEY not in json.dumps(test)

        # 2. bring cases; only accepted ones run
        pack = t.post("/packs", {"name": "Policies"}, 201)["id"]
        report = t.upload(pack, *CASES)
        assert (report["saved"], report["refused"]) == (7, 0)
        ids = [c["id"] for c in CASES[:-1]]
        t.post(f"/packs/{pack}/review", {"status": "accepted", "case_ids": ids})

        # 3. estimate, then run
        spec = {"target_id": target, "client_pack": {"pack_id": pack}, "release_label": "v1"}
        estimate = t.post("/runs/estimate", spec)
        assert estimate["cases"] == 6 and estimate["requests"][0]["requests"] == 7
        first = await t.finished(**spec)
        t.put(f"/targets/{target}", {**settings, "url": url_2})
        second = await t.finished(**{**spec, "release_label": "v2"})

        # 4. read, compare, history, export
        results = t.get(f"/runs/{first}/results")
        overall = results["subjects"][0]["overall"]
        assert (overall["passed"], overall["failed"], overall["skipped"]) == (5, 1, 0)
        assert results["subjects"][0]["by"]["language"]["hi"]["passed"] == 1
        diff = t.get(f"/compare?before={first}&after={second}")
        assert [f["case_id"] for f in diff["fixed"]] == ["limit"] and not diff["broken"]
        assert not diff["gap_is_real"]  # one case proves nothing
        history = t.get(f"/targets/{target}/history")
        assert [h["release_label"] for h in history] == ["v1", "v2"]
        assert history[0]["fingerprint"] == history[1]["fingerprint"]
        for kind in ("html", "json"):
            made = t.post(f"/runs/{first}/reports", {"format": kind}, 201)
            text = t.http.get(f"/api/v1/reports/{made['id']}/download").text
            assert "limit" in text and "95% Wilson" in text and KEY not in text

        # 5. the CLI, with the same cases against the same system, gives the same numbers
        exported = tmp_path / "policies.jsonl"
        exported.write_text(t.get(f"/packs/{pack}/versions/1/export"), "utf-8")
        config = tmp_path / "config.yaml"
        same_target = {
            "type": "http_app", "url": url_1, "answer_path": "$.data.text",
            "body_template": {"q": "{{input}}", "past": "{{history}}"}, "trace_path": "$.trace",
            "headers_env": {"X-Api-Key": "BOT_KEY"},
        }  # fmt: skip
        config.write_text(
            yaml.safe_dump({"run": {"output_dir": str(tmp_path / "cli")},
                            "targets": {"Bank bot": same_target}})
        )  # fmt: skip
        args = ["evals", "run", "--pack", str(exported), "--target", "Bank bot", "-c", str(config)]
        import asyncio

        done = await asyncio.to_thread(CliRunner().invoke, cli, args, env={"BOT_KEY": KEY})
        assert done.exit_code == 0, done.output
        [summary] = [json.loads(p.read_text()) for p in (tmp_path / "cli").glob("*/summary.json")]
        cli_stats = summary["summary"]["targets"][0]
        for name in ("passed", "failed", "errors", "skipped"):
            assert cli_stats["overall"][name] == overall[name]
        assert cli_stats["pass_rate"] == overall["pass_rate"]
        assert cli_stats["pass_rate_ci95"] == [overall["low"], overall["high"]]

    # 6. keys were never stored, and deletion really deletes
    assert MARKER.encode() in on_disk(t.home) and KEY.encode() not in on_disk(t.home)
    workspace = t.ctx.workspace_id
    t.post("/delete-all-data", {"confirm": "yes"}, 422)
    gone = t.post("/delete-all-data", {"confirm": "delete all data"})
    assert gone["runs"] == 2 and gone["answers"] == 12
    left = on_disk(t.home)
    for trace in (MARKER, "Bank bot", "Policies", "शुल्क", "₹1 lakh", first):
        assert trace.encode() not in left, trace
    assert t.secrets.get(workspace, target) is None
    assert t.get("/runs") == t.get("/packs") == t.get("/targets") == t.get("/reports") == []
    assert [e["action"] for e in t.get("/audit")] == ["delete all data"]
    assert t.get("/me")["workspace"] == "My workspace"  # the workspace itself stays
