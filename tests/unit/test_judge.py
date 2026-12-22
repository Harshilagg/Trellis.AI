import pytest

from tests.factories import make_case
from tests.fakes import InMemoryCache, ScriptedTarget
from trellis_evals.adapters.judges.openai_judge import (
    PROMPT_VERSION,
    OpenAIJudge,
    load_prompt,
    parse_verdict,
)
from trellis_evals.application.caching_judge import CachingJudge
from trellis_evals.domain.errors import JudgeError
from trellis_evals.domain.models import JudgeRequest

GOOD = '{"passed": true, "score": 0.9, "reason": "Grounded in context."}'
REQUEST = JudgeRequest(case=make_case(context=["UPI limit ₹1 lakh"]), answer="₹1 lakh", rubric="r")


def test_prompt_is_versioned_and_loadable() -> None:
    assert "JSON" in load_prompt(PROMPT_VERSION)


@pytest.mark.parametrize(
    "bad",
    [
        '{"passed": "yes", "score": 1, "reason": "x"}',
        '{"passed": true, "score": 2, "reason": "x"}',
        '{"passed": true, "score": 1}',
        "Sure! The answer passes.",
        '{"passed": true, "score": 1, "reason": "x", "extra": 1}',
    ],
)
def test_parse_verdict_is_strict(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_verdict(bad)


def test_parse_verdict_accepts_fenced_json() -> None:
    assert parse_verdict(f"```json\n{GOOD}\n```").passed is True


async def test_judge_retries_on_bad_json() -> None:
    llm = ScriptedTarget(["not json", GOOD])
    result = await OpenAIJudge(llm, model="judge-m").judge(REQUEST)
    assert result.score == 0.9
    assert len(llm.requests) == 2
    assert "valid" in llm.requests[1].messages[-1].content
    assert "₹1 lakh" in llm.requests[0].messages[1].content


async def test_judge_gives_up_with_judge_error() -> None:
    with pytest.raises(JudgeError):
        await OpenAIJudge(ScriptedTarget(["x", "y"]), model="m", max_attempts=2).judge(REQUEST)


async def test_caching_judge_hits_cache_on_repeat() -> None:
    llm = ScriptedTarget([GOOD])
    judge = CachingJudge(OpenAIJudge(llm, model="m"), InMemoryCache())
    first = await judge.judge(REQUEST)
    second = await judge.judge(REQUEST)
    assert first == second
    assert (judge.hits, judge.misses) == (1, 1)
    assert len(llm.requests) == 1
