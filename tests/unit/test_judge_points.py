"""A judge that is asked point by point, and the check on retrieved sources."""

import json

import pytest

from tests.factories import make_case
from trellis_core.domain.errors import JudgeError, PackValidationError
from trellis_core.domain.results import GradeResult, GraderSpec, JudgeIdentity, JudgeRequest
from trellis_core.domain.traces import Trace, merge_traces
from trellis_core.graders.llm_judge import llm_judge_factory
from trellis_core.graders.sources import SourcesRetrievedGrader
from trellis_core.judges.openai_judge import parse_points
from trellis_core.targets._traces import parse_trace

POINTS = [
    {"point": "Says 5 days", "category": "accuracy", "required": True},
    {"point": "Is kind", "category": "completeness", "required": True},
    {"point": "Mentions care", "category": "policy", "required": False},
]


def reply(*results: str) -> str:
    said = [{"n": n, "result": r, "reason": f"r{n}"} for n, r in enumerate(results, 1)]
    return json.dumps({"points": said[::-1]})  # in any order


class Judge:
    identity = JudgeIdentity(model="m", prompt_version="v")

    def __init__(self, *results: str) -> None:
        self._results = results

    async def judge(self, request: JudgeRequest) -> GradeResult:
        assert request.points == [p["point"] for p in POINTS] and not request.rubric
        return parse_points(reply(*self._results), request.points)


@pytest.mark.parametrize(
    ("results", "passed", "reason"),
    [
        (("pass", "pass", "fail"), True, "every point holds"),
        (("fail", "pass", "pass"), False, "r1"),
        (("fail", "unsure", "pass"), False, "r1"),
        (("pass", "unsure", "pass"), None, "the judge could not tell: r2"),
        (("pass", "pass", "unsure"), True, "every point holds"),
    ],
)
async def test_only_required_points_decide(
    results: tuple[str, ...], passed: bool | None, reason: str
) -> None:
    grader = llm_judge_factory(Judge(*results))(
        GraderSpec(type="llm_judge", params={"points": POINTS})
    )
    result = await grader.grade(make_case(), "answer")
    assert (result.passed, result.reason) == (passed, reason)
    assert result.points and [p.category for p in result.points] == [
        "accuracy", "completeness", "policy",
    ]  # fmt: skip
    assert [p.reason for p in result.points] == ["r1", "r2", "r3"]


@pytest.mark.parametrize(
    "text",
    [
        "no idea", "{}", reply("pass"), reply("pass", "pass", "pass"), reply("pass", "maybe"),
        json.dumps({"points": [{"n": 1, "result": "pass"}] * 2}),
    ],
)  # fmt: skip
def test_a_reply_that_leaves_out_or_repeats_a_point_is_refused(text: str) -> None:
    with pytest.raises(ValueError):
        parse_points(text, ["a", "b"])


async def test_a_judge_that_ignores_the_points_is_an_error_not_a_pass() -> None:
    class Old(Judge):
        async def judge(self, request: JudgeRequest) -> GradeResult:
            return GradeResult.ok()

    grader = llm_judge_factory(Old())(GraderSpec(type="llm_judge", params={"points": POINTS}))
    result = await grader.grade(make_case(), "answer")
    assert result.passed is None and "every point" in result.reason
    assert issubclass(JudgeError, Exception)


@pytest.mark.parametrize("params", [{}, {"rubric": "a", "points": POINTS}, {"points": []}])
def test_a_rubric_or_points_but_not_both(params: dict[str, object]) -> None:
    with pytest.raises(PackValidationError):
        llm_judge_factory(None)(GraderSpec(type="llm_judge", params=params))


# ---------------------------------------------------------------- sources


@pytest.mark.parametrize(
    ("sources", "passed"),
    [
        (["policy#3"], True), (["POLICY#3"], True), (["policy"], True),
        (["Refunds take 5 days"], True), (["policy#31"], False), (["olicy"], False),
        (["policy#3", "fees#1"], False),
    ],
)  # fmt: skip
async def test_sources_are_found_by_name_or_text(sources: list[str], passed: bool) -> None:
    trace = parse_trace(
        [{"type": "retrieved", "passages": [{"id": "policy#3", "text": "Refunds take 5  days."}]}],
        "bot",
    )
    assert trace is not None
    grader = SourcesRetrievedGrader.from_spec(
        GraderSpec(type="sources_retrieved", params={"sources": sources})
    )
    assert (await grader.grade_trace(make_case(), "", trace)).passed is passed


async def test_finding_nothing_fails_but_not_reporting_it_does_not() -> None:
    grader = SourcesRetrievedGrader.from_spec(
        GraderSpec(type="sources_retrieved", params={"sources": ["policy#31"]})
    )
    case = make_case()
    nothing = parse_trace([{"type": "retrieved", "passages": []}], "bot")
    silent = parse_trace({"steps": [{"type": "tool_call", "name": "x"}], "agent": "a"}, "bot")
    longer = parse_trace([{"type": "retrieved", "passages": ["policy#3"]}], "bot")
    assert nothing and silent and longer
    assert (await grader.grade(case, "")).passed is None
    assert (await grader.grade_trace(case, "", nothing)).passed is False
    assert (await grader.grade_trace(case, "", silent)).passed is None
    assert (await grader.grade_trace(case, "", longer)).passed is False
    for traces, passed in (([silent, silent], None), ([silent, nothing], False)):
        merged = merge_traces(traces)
        assert isinstance(merged, Trace)
        assert (await grader.grade_trace(case, "", merged)).passed is passed
