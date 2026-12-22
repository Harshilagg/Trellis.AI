"""Liskov contract: every Judge (and decorator) returns a GradeResult and exposes identity."""

from collections.abc import Callable

import pytest

from tests.factories import make_case
from tests.fakes import InMemoryCache, ScriptedTarget
from trellis_evals.adapters.judges.openai_judge import OpenAIJudge
from trellis_evals.application.caching_judge import CachingJudge
from trellis_evals.domain.models import GradeResult, JudgeIdentity, JudgeRequest
from trellis_evals.domain.ports import Judge

GOOD = '{"passed": false, "score": 0.1, "reason": "Unsupported claim."}'

BUILDERS: dict[str, Callable[[], Judge]] = {
    "openai_judge": lambda: OpenAIJudge(ScriptedTarget([GOOD]), model="m"),
    "caching_judge": lambda: CachingJudge(
        OpenAIJudge(ScriptedTarget([GOOD]), model="m"), InMemoryCache()
    ),
}


@pytest.mark.parametrize("build", BUILDERS.values(), ids=BUILDERS.keys())
async def test_judge_contract(build: Callable[[], Judge]) -> None:
    judge = build()
    assert isinstance(judge, Judge)
    assert isinstance(judge.identity, JudgeIdentity)
    result = await judge.judge(JudgeRequest(case=make_case(), answer="a", rubric="r"))
    assert isinstance(result, GradeResult)
    assert result.passed is False
