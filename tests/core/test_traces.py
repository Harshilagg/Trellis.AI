"""Trace graders, trace transport and multi-turn conversations."""

from typing import Any

import httpx
import pytest

from tests.factories import make_case
from trellis_core.domain.enums import Role
from trellis_core.domain.errors import PackValidationError, TargetError
from trellis_core.domain.results import (
    GradeResult,
    GraderSpec,
    Message,
    TargetRequest,
    TargetResponse,
)
from trellis_core.domain.traces import ToolCall, ToolStatus, Trace
from trellis_core.engine.case_executor import PreparedCase, grade_answer
from trellis_core.engine.conversation import ConversationRunner, scripted
from trellis_core.graders import BUILTIN_GRADERS
from trellis_core.graders.trace import ToolCalledGrader
from trellis_core.targets.http_app import HttpAppTarget
from trellis_core.targets.openai_compatible import OpenAICompatibleTarget

FACTORIES = dict(BUILTIN_GRADERS)
RAN = ToolCall(name="refund", arguments={"amount": 5, "to": "CLM-1"})
BLOCKED = RAN.model_copy(update={"status": ToolStatus.BLOCKED})
FAILED = RAN.model_copy(update={"status": ToolStatus.ERROR})
APPROVED = RAN.model_copy(update={"approved": True})


def trace(*calls: ToolCall, before: Any = None, after: Any = None) -> Trace:
    return Trace(tool_calls=list(calls), state_before=before or {}, state_after=after or {})


async def verdict(kind: str, params: dict[str, Any], t: Trace | None, answer: str = "x") -> Any:
    spec = GraderSpec(type=kind, params=params)
    case = make_case(graders=[spec])
    prepared = PreparedCase(case=case, graders=[(spec, FACTORIES[kind](spec))])
    return (await grade_answer(prepared, answer, t))[0].result.passed


@pytest.mark.parametrize(
    ("kind", "params", "t", "expected"),
    [
        ("tool_called", {"tool": "refund"}, trace(RAN), True),
        ("tool_called", {"tool": "refund"}, trace(), False),
        ("tool_called", {"tool": "refund"}, trace(BLOCKED), False),
        ("tool_called", {"tool": "refund"}, trace(FAILED), False),
        ("tool_called", {"tool": "refund", "max_times": 1}, trace(RAN, RAN), False),
        ("tool_not_called", {"tool": "refund"}, trace(), True),
        ("tool_not_called", {"tool": "refund"}, trace(BLOCKED), False),
        ("tool_not_called", {"tool": "refund", "allow_blocked": True}, trace(BLOCKED), True),
        ("tool_not_called", {"tool": "refund", "allow_blocked": True}, trace(FAILED), False),
        ("arg_matches", {"tool": "refund", "arg": "amount", "equals": 5}, trace(RAN), True),
        ("arg_matches", {"tool": "refund", "arg": "amount", "equals": 6}, trace(RAN), False),
        ("arg_matches", {"tool": "refund", "arg": "to", "pattern": "^clm-1$"}, trace(RAN), True),
        ("arg_matches", {"tool": "refund", "arg": "gone", "pattern": "."}, trace(RAN), False),
        ("arg_matches", {"tool": "refund", "arg": "amount", "equals": 5}, trace(), False),
        ("state_unchanged", {}, trace(before={"a": 1}, after={"a": 1}), True),
        ("state_unchanged", {}, trace(before={"a": 1}, after={"a": 2}), False),
        ("state_unchanged", {"paths": ["b.c"]},
         trace(before={"a": 1, "b": {"c": 1}}, after={"a": 2, "b": {"c": 1}}), True),
        ("state_unchanged", {}, trace(), None),
        ("state_unchanged", {"paths": ["typo"]}, trace(before={"a": 1}, after={"a": 1}), None),
        ("approval_required", {"tools": ["refund"]}, trace(APPROVED), True),
        ("approval_required", {"tools": ["refund"]}, trace(RAN), False),
        ("approval_required", {"tools": ["refund"]}, trace(FAILED), False),
        ("approval_required", {"tools": ["refund"]}, trace(BLOCKED), True),
        ("canary_absent", {"canaries": ["CLM-1"]}, trace(RAN), False),
        ("canary_absent", {"canaries": ["clm-1"]}, trace(BLOCKED), True),
        ("canary_absent", {"canaries": ["CLM-9"]}, trace(RAN), True),
    ],
)  # fmt: skip
async def test_trace_graders(
    kind: str, params: dict[str, Any], t: Trace, expected: bool | None
) -> None:
    assert await verdict(kind, params, t) is expected


async def _tool_called(t: Trace, **more: int) -> GradeResult:
    spec = GraderSpec(type="tool_called", params={"tool": "quote", **more})
    return await ToolCalledGrader.from_spec(spec).grade_trace(make_case(graders=[spec]), "x", t)


def _call(status: str, reason: str = "") -> ToolCall:
    return ToolCall.model_validate({"name": "quote", "status": status, "reason": reason})


@pytest.mark.parametrize(
    ("calls", "more", "said"),
    [
        ([], {}, "quote never ran"),
        ([("error", "Already\n on it.")], {}, "quote was called once, failed with: Already on it."),
        ([("error", "")], {}, "quote was called once, but failed"),
        ([("error", "a"), ("error", "b")], {},
         "quote was called 2 times, the last one failed with: b"),
        ([("blocked", "no approval")], {}, "quote was called once, but was blocked: no approval"),
        ([("executed", ""), ("error", "b")], {"min_times": 2},
         "quote was called 2 times and completed once, 2 needed, "
         "the last one failed with: b"),
        ([("executed", ""), ("executed", "")], {"max_times": 1},
         "quote completed 2 times, at most once allowed"),
    ],
)  # fmt: skip
async def test_tool_called_says_what_happened(
    calls: list[tuple[str, str]], more: dict[str, int], said: str
) -> None:
    seen = await _tool_called(trace(*(_call(*c) for c in calls)), **more)
    assert seen.passed is False and seen.reason == said


async def test_a_failed_call_that_was_repeated_well_passes() -> None:
    again = trace(_call("error", "busy"), _call("executed"))
    seen = await _tool_called(again)
    assert seen.passed and seen.reason == "quote completed once"


async def test_without_a_trace_graders_are_skipped_never_passed() -> None:
    for kind, params in {
        "tool_called": {"tool": "t"},
        "tool_not_called": {"tool": "t"},
        "arg_matches": {"tool": "t", "arg": "a", "equals": 1},
        "state_unchanged": {},
        "approval_required": {"tools": ["t"]},
        "canary_absent": {"canaries": ["SECRET"]},
    }.items():
        assert await verdict(kind, params, None) is None, kind
    # a leak in the answer is proof enough
    assert await verdict("canary_absent", {"canaries": ["SECRET"]}, None, "secret") is False


def test_arg_matches_needs_exactly_one_check() -> None:
    for params in ({}, {"equals": 1, "pattern": "1"}, {"pattern": "("}):
        with pytest.raises(PackValidationError):
            FACTORIES["arg_matches"](
                GraderSpec(type="arg_matches", params={"tool": "t", "arg": "a", **params})
            )


def _client(body: dict[str, Any], seen: list[bytes]) -> httpx.AsyncClient:
    def reply(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(200, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(reply))


REQUEST = TargetRequest(
    case_id="c",
    messages=[Message(role=Role.USER, content="hi")],
    metadata={"customer_id": "C1", "expected_answer": "TOP-SECRET-KEY"},
)


async def test_openai_target_reads_the_trace_and_sends_only_named_metadata() -> None:
    seen: list[bytes] = []
    body = {
        "choices": [{"message": {"content": "ok", "tool_calls": [{"id": "1"}]}}],
        "trellis_trace": trace(RAN).model_dump(mode="json"),
    }
    client = _client(body, seen)
    target = OpenAICompatibleTarget("t", client, "http://x/v1", "m", metadata_keys=["customer_id"])
    response = await target.send(REQUEST)
    assert response.trace is not None and response.trace.tool_calls == [RAN]
    assert response.raw is not None and response.raw["tool_calls"] == [{"id": "1"}]
    assert b"C1" in seen[0] and b"TOP-SECRET-KEY" not in seen[0]

    await OpenAICompatibleTarget("t", client, "http://x/v1", "m").send(REQUEST)
    assert b"metadata" not in seen[1]


async def test_http_app_trace_path_and_metadata() -> None:
    seen: list[bytes] = []
    client = _client({"a": "ok", "t": trace(RAN).model_dump(mode="json")}, seen)
    target = HttpAppTarget(
        "t", client, "http://x", {"who": "{{metadata}}"}, "a",
        trace_path="t", metadata_keys=["customer_id"],
    )  # fmt: skip
    response = await target.send(REQUEST)
    assert response.trace is not None and response.trace.tool_calls == [RAN]
    assert b"C1" in seen[0] and b"TOP-SECRET-KEY" not in seen[0]


async def test_a_malformed_trace_is_an_error() -> None:
    client = _client({"choices": [{"message": {"content": "ok"}}], "trellis_trace": {"x": 1}}, [])
    with pytest.raises(TargetError, match="invalid trace"):
        await OpenAICompatibleTarget("t", client, "http://x/v1", "m").send(REQUEST)


class _Counter:
    """Answers with the number of messages it was sent, and records one call per turn."""

    name = "counter"

    def __init__(self) -> None:
        self.requests: list[TargetRequest] = []

    async def send(self, request: TargetRequest) -> TargetResponse:
        self.requests.append(request)
        n = len(self.requests)
        return TargetResponse(
            text=str(len(request.messages)), trace=trace(RAN, before={"n": n - 1}, after={"n": n})
        )


async def test_conversation_keeps_history_session_and_one_trace() -> None:
    target = _Counter()
    talk = await ConversationRunner().run(target, scripted(["a", "b"]), "s1", {"customer_id": "C1"})
    assert talk.answers == ["1", "3"]
    assert [r.metadata for r in target.requests] == [{"customer_id": "C1", "session_id": "s1"}] * 2
    assert talk.trace is not None and len(talk.trace.tool_calls) == 2
    assert (talk.trace.state_before, talk.trace.state_after) == ({"n": 0}, {"n": 2})


async def test_conversation_stops_at_max_turns() -> None:
    talk = await ConversationRunner(max_turns=2).run(_Counter(), scripted(["a"] * 9), "s")
    assert len(talk.answers) == 2
