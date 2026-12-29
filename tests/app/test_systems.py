"""Connecting a system without knowing its format, the playground, and the summaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.app.conftest import CASE, TARGET, Trellis
from trellis_app.adapters.secrets import EncryptedFileSecrets
from trellis_app.domain.errors import Unavailable
from trellis_app.domain.replies import answer_places, the_answer_place
from trellis_core.domain.errors import ConfigError

HI = "Hello, how can I help you today?"


def places(reply: Any) -> list[str]:
    return [p.path for p in answer_places(reply, "Hello!")]


def test_the_answer_is_found_in_common_replies() -> None:
    assert places({"data": {"reply": HI}, "id": "a1b2"}) == ["$.data.reply"]
    assert places([{"output": [{"text": HI}]}]) == ["$[0].output[0].text"]
    assert places({"question": "Hello!", "said": HI}) == ["$.said"]  # not the question itself
    assert places({"url": "https://x.test/a", "trace_id": "9f-3"}) == []
    assert places({"a.b": {"text": HI}}) == []  # the path syntax can't name this field


def test_only_a_clear_answer_place_is_used_by_itself() -> None:
    def chosen(reply: Any) -> str | None:
        return the_answer_place(answer_places(reply, "Hello!"))

    assert chosen({"reply": HI, "note": "Served by region two"}) == "$.reply"
    assert chosen({"reply": HI, "message": "All went well"}) is None
    assert chosen({"said": HI}) is None


def test_text_in_the_steps_is_not_taken_for_the_answer() -> None:
    reply = {"reply": "Hi there", "log": [{"text": "Refunds take 5 days"}], "logs": {}}
    assert the_answer_place(answer_places(reply, "Hello!")) is None
    assert the_answer_place(answer_places(reply, "Hello!", "$.log")) == "$.reply"
    sources = {"reply": "Hi there", "sources": [{"text": "Refunds take 5 days"}]}
    assert the_answer_place(answer_places(sources, "Hello!")) == "$.reply"


def test_connecting_fills_in_the_answer_place(trellis: Trellis) -> None:
    target = trellis.add_target(answer_path=None)["id"]
    seen = trellis.post(f"/targets/{target}/test")
    assert seen["ok"] and seen["answer_path_saved"] == "$.reply"
    assert trellis.get(f"/targets/{target}")["answer_path"] == "$.reply"


def test_a_person_chooses_between_several_places(trellis: Trellis) -> None:
    trellis.network.answer = lambda body: {"reply": "Hello there you", "message": "All went well"}
    target = trellis.add_target(answer_path=None)["id"]
    seen = trellis.post(f"/targets/{target}/test")
    assert not seen["ok"] and "choose where the answer is" in seen["reason"]
    assert [p["path"] for p in seen["answer_places"]] == ["$.reply", "$.message"]
    pack = trellis.add_pack(CASE)
    refused = trellis.start(422, target_id=target, client_pack={"pack_id": pack})
    assert "isn't ready" in refused["error"]["message"]
    trellis.post(f"/targets/{target}/ask", {"question": "hi"}, 422)


def test_a_wrong_answer_place_gets_suggestions(trellis: Trellis) -> None:
    target = trellis.add_target(answer_path="$.wrong")["id"]
    seen = trellis.post(f"/targets/{target}/test")
    assert not seen["ok"] and [p["path"] for p in seen["answer_places"]] == ["$.reply"]
    assert trellis.get(f"/targets/{target}")["answer_path"] == "$.wrong"  # the user's choice stays


def test_playground_answers_with_steps_and_stores_nothing(trellis: Trellis) -> None:
    steps = [{"type": "tool_call", "name": "find", "arguments": {"q": "a"}}]
    trellis.network.answer = lambda body: {"reply": f"re: {body['q']}", "steps": steps}
    target = trellis.add_target(key="sk-very-secret-key", trace_path="$.steps")["id"]
    said = trellis.post(f"/targets/{target}/ask", {"question": "Where is my parcel?"})
    assert said["ok"] and said["answer"] == "re: Where is my parcel?"
    assert said["trace"]["tool_calls"][0]["name"] == "find"
    assert said["left_today"] == 499
    stored = b"".join(p.read_bytes() for p in (trellis.home / "app").iterdir())
    assert b"parcel" not in stored


def test_playground_keeps_to_the_daily_limit(trellis: Trellis) -> None:
    target = trellis.add_target(daily_request_cap=1)["id"]
    assert trellis.post(f"/targets/{target}/ask", {"question": "one"})["left_today"] == 0
    trellis.post(f"/targets/{target}/ask", {"question": "two"}, 409)
    assert len(trellis.network.client) == 1


def test_playground_says_why_there_is_no_answer(trellis: Trellis) -> None:
    trellis.network.answer = lambda body: httpx.Response(503)
    target = trellis.add_target()["id"]
    said = trellis.post(f"/targets/{target}/ask", {"question": "hi"})
    assert not said["ok"] and said["answer"] is None and "503" in said["reason"]


def test_playground_hides_a_key_the_system_repeats(trellis: Trellis) -> None:
    trellis.network.answer = lambda body: {"reply": "my key is sk-very-secret-key"}
    target = trellis.add_target(key="sk-very-secret-key")["id"]
    said = trellis.post(f"/targets/{target}/ask", {"question": "hi"})
    assert "sk-very-secret-key" not in json.dumps(said)


async def test_overview_compares_only_the_same_cases(trellis: Trellis) -> None:
    empty = trellis.get("/overview")
    assert empty == {"systems": [], "runs": [], "client_packs": 0}
    target = trellis.add_target()["id"]
    one, two = trellis.add_pack(CASE), trellis.add_pack({**CASE, "id": "c2"}, name="Other")
    first = await trellis.finished(target_id=target, client_pack={"pack_id": one})
    await trellis.finished(target_id=target, client_pack={"pack_id": two})
    [system] = trellis.get("/overview")["systems"]
    assert system["previous"] is None  # other cases, so not comparable
    last = await trellis.finished(target_id=target, client_pack={"pack_id": one})
    seen = trellis.get("/overview")
    [system] = seen["systems"]
    assert (system["latest"]["run_id"], system["previous"]["run_id"]) == (last, first)
    assert (system["runs"], system["open_run"], seen["client_packs"]) == (3, None, 2)
    assert seen["runs"][0]["run"]["id"] == last


async def test_packs_and_activity_of_one_system(trellis: Trellis) -> None:
    target, other = trellis.add_target()["id"], trellis.add_target(name="Other bot")["id"]
    pack = trellis.add_pack(CASE)
    run = await trellis.finished(target_id=target, client_pack={"pack_id": pack})
    [use] = trellis.get(f"/targets/{target}/packs")
    assert (use["pack_id"], use["version"], use["runs"], use["last_run_id"]) == (pack, 1, 1, run)
    trellis.delete(f"/packs/{pack}")
    assert trellis.get(f"/targets/{target}/packs")[0]["pack_id"] is None
    assert trellis.get(f"/targets/{other}/packs") == []
    trellis.put(f"/targets/{target}", {**TARGET, "name": "Renamed bot"})
    done = [e["action"] for e in trellis.get("/audit", params={"target": target})]
    assert done == ["edit target", "start run", "add target"]
    assert [e["action"] for e in trellis.get("/audit", params={"target": other})] == ["add target"]
    trellis.get("/audit", 404, params={"target": "tgt_none"})


def test_activity_finds_entries_written_before_ids_were_stored(trellis: Trellis) -> None:
    target = trellis.add_target()["id"]
    trellis.app.audit.record(trellis.ctx, "edit target", target="Support bot")
    trellis.app.audit.record(trellis.ctx, "edit target", target="Another bot")
    seen = trellis.get("/audit", params={"target": target})
    assert [e["action"] for e in seen] == ["edit target", "add target"]


def test_keys_in_a_file_are_encrypted(tmp_path: Path) -> None:
    file, secret = tmp_path / "app" / "keys.json", "s" * 40
    EncryptedFileSecrets(file, secret).put("org", "tgt", "client-key-123")
    assert "client-key-123" not in file.read_text() and file.stat().st_mode & 0o077 == 0
    again = EncryptedFileSecrets(file, secret)
    assert again.get("org", "tgt") == "client-key-123" and again.get("org", "x") is None
    with pytest.raises(Unavailable, match="Enter the key again"):
        EncryptedFileSecrets(file, "t" * 40).get("org", "tgt")
    again.delete("org", "tgt")
    assert again.get("org", "tgt") is None
    with pytest.raises(ConfigError):
        EncryptedFileSecrets(file, "short")
