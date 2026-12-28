"""Core pieces that client runs rely on: step traces, turns, regrading, shared budgets."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.enums import Category
from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import (
    JUDGE_ERROR_PREFIX,
    CaseResult,
    GradeResult,
    GraderOutcome,
    Message,
    TargetRequest,
    TargetResponse,
)
from trellis_core.domain.traces import ToolStatus
from trellis_core.engine.case_executor import PreparedCase, finish_grades
from trellis_core.engine.conversation import talk
from trellis_core.guard.llm_guard import WINDOW, UsageLedger
from trellis_core.stats.comparison import flip_p_value
from trellis_core.targets._traces import parse_trace
from trellis_core.targets.http_app import HttpAppTarget
from trellis_core.targets.openai_compatible import OpenAICompatibleTarget


def request(text: str = "hi") -> TargetRequest:
    return TargetRequest(case_id="c", messages=[Message(role="user", content=text)])


# ---------------------------------------------------------------- traces
def test_steps_become_a_trace() -> None:
    steps = [
        {"type": "retrieved", "passages": ["p1", {"id": "doc#2", "text": "fees"}]},
        {"type": "model_call", "model": "m", "output": "thinking"},
        {"type": "tool_call", "id": "1", "name": "pay", "arguments": {"n": 1}},
        {"type": "tool_call", "id": "2", "name": "pay", "arguments": {"n": 2}, "approved": True},
        {"type": "tool_result", "id": "2", "result": {"ok": True}},
        {"type": "tool_result", "name": "pay", "error": "no funds"},
    ]
    for raw in (steps, {"steps": steps, "state_before": {}, "state_after": {"a": 1}}):
        trace = parse_trace(raw, "t")
        assert trace is not None
        first, second = trace.tool_calls
        assert (first.status, first.reason) == (ToolStatus.ERROR, "no funds")
        assert second.result == {"ok": True} and second.approved
        assert trace.retrieved == ["p1", "doc#2: fees"]


@pytest.mark.parametrize(
    "raw",
    [
        [{"type": "dance"}], ["text"], {"steps": 5}, [{"type": "tool_call"}],
        [{"type": "tool_result", "name": "pay"}],
    ],
)  # fmt: skip
def test_a_malformed_trace_is_an_error_not_a_pass(raw: Any) -> None:
    with pytest.raises(TargetError, match="invalid trace"):
        parse_trace(raw, "t")


async def test_tool_calls_beside_text_are_kept() -> None:
    call = {"function": {"name": "refund", "arguments": '{"amount": 5}'}}
    message = {"content": "I'll refund you.", "tool_calls": [call]}
    reply = httpx.MockTransport(
        lambda _: httpx.Response(200, json={"choices": [{"message": message}]})
    )
    async with httpx.AsyncClient(transport=reply) as client:
        said = await OpenAICompatibleTarget("t", client, "http://x", "m").send(request())
    assert said.text == "I'll refund you." and said.raw is not None and "tool_calls" in said.raw
    assert said.trace is not None
    [asked] = said.trace.tool_calls
    assert (asked.name, asked.arguments, asked.status) == (
        "refund", {"amount": 5}, ToolStatus.REQUESTED,
    )  # fmt: skip


async def test_a_reply_without_its_trace_is_graded_without_one() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"a": "ok"}))
    async with httpx.AsyncClient(transport=transport) as client:
        target = HttpAppTarget("t", client, "http://x", {"q": "{{input}}"}, "$.a", trace_path="$.t")
        said = await target.send(request())
    assert said.trace is None


# ---------------------------------------------------------------- turns
class Echo:
    name = "echo"

    def __init__(self) -> None:
        self.seen: list[list[str]] = []

    async def send(self, request: TargetRequest) -> TargetResponse:
        self.seen.append([m.content for m in request.messages])
        return TargetResponse(text=f"re: {request.messages[-1].content}")


async def test_each_turn_sends_the_conversation_so_far() -> None:
    target = Echo()
    said = await talk(target, request("one"), ["two"])
    assert target.seen == [["one"], ["one", "re: one", "two"]]
    assert said.answers == ["re: one", "re: two"] and said.usage is None


def test_follow_ups_leave_old_cases_unchanged() -> None:
    spec = {"id": "a", "category": Category.GROUNDEDNESS, "input": "q",
            "graders": [GraderSpec(type="max_words", params={"n": 5})]}  # fmt: skip
    assert "follow_ups" not in TestCase(**spec).model_dump(mode="json")
    assert TestCase(**spec, follow_ups=["b"]).model_dump(mode="json")["follow_ups"] == ["b"]


# ---------------------------------------------------------------- finishing a run
class Judge:
    calls = 0

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        self.calls += 1
        return GradeResult(passed=True, score=1.0, reason="fine")


async def test_only_the_missing_judge_call_is_repeated() -> None:
    specs = [GraderSpec(type="llm_judge", params={"rubric": r}) for r in ("a", "b")]
    case = TestCase(id="c", category=Category.GROUNDEDNESS, input="q", graders=specs)
    waiting = GradeResult(passed=None, score=0.0, reason=f"{JUDGE_ERROR_PREFIX}: limit")
    done = GradeResult(passed=False, score=0.0, reason="decided")
    saved = CaseResult(
        case_id="c", category=case.category, target="t", repeat=0, answer="x",
        started_at=datetime(2026, 12, 28, tzinfo=UTC),
        grades=[
            GraderOutcome(grader="llm_judge", result=r) for r in (done, waiting)
        ],
    )  # fmt: skip
    judge = Judge()
    grades = await finish_grades(PreparedCase(case, [(s, judge) for s in specs]), saved)
    assert [g.result.reason for g in grades] == ["decided", "fine"] and judge.calls == 1


# ---------------------------------------------------------------- budgets and comparisons
def test_two_processes_share_one_budget(tmp_path: Path) -> None:
    now = datetime(2026, 12, 28, 9, tzinfo=UTC)
    worker, cli = (UsageLedger(tmp_path / "usage.jsonl", lambda: now) for _ in range(2))
    worker.record("groq", "m", "a")
    cli.record("groq", "m", "b")
    assert worker.used_by_model("groq", "m") == cli.used_by_model("groq", "m") == 2
    with (tmp_path / "usage.jsonl").open("a") as handle:
        row = json.dumps({"ts": now.isoformat(), "provider": "groq", "model": "m", "run": "c"})
        handle.write(row[:20])
        handle.flush()
        assert cli.used_by_provider("groq") == 2  # half a line isn't counted yet
        handle.write(row[20:] + "\n")
    assert cli.used_by_provider("groq") == 3


def test_when_the_next_request_fits(tmp_path: Path) -> None:
    clock = [datetime(2026, 12, 28, 9, tzinfo=UTC)]
    ledger = UsageLedger(tmp_path / "usage.jsonl", lambda: clock[0])
    first = clock[0]
    for _ in range(3):
        ledger.record("groq", "m", "a")
        clock[0] += timedelta(hours=1)
    assert ledger.free_at("groq", "m", cap=4) == clock[0]
    assert ledger.free_at("groq", "m", cap=3) == first + WINDOW
    assert ledger.free_at("groq", None, cap=2) == first + timedelta(hours=1) + WINDOW


@pytest.mark.parametrize(
    ("fixed", "broken", "p"), [(0, 0, 1.0), (5, 0, 0.0625), (6, 0, 0.03125), (4, 4, 1.0)]
)
def test_flip_p_value(fixed: int, broken: int, p: float) -> None:
    assert flip_p_value(fixed, broken) == flip_p_value(broken, fixed) == pytest.approx(p)
