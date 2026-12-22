"""llm_judge grader: delegates to a Judge port with a per-case rubric."""

from __future__ import annotations

import logging

from pydantic import Field

from trellis_evals.adapters.graders._params import GraderParams, parse_params
from trellis_evals.domain.errors import JudgeError
from trellis_evals.domain.models import GradeResult, GraderSpec, JudgeRequest, TestCase
from trellis_evals.domain.ports import GraderFactory, Judge

logger = logging.getLogger(__name__)

NO_JUDGE_REASON = "no judge configured"


class LlmJudgeParams(GraderParams):
    """The rubric the judge applies to this case."""

    rubric: str = Field(min_length=1)


class LlmJudgeGrader:
    """Grades with an LLM judge; skips (passed=None) when no judge is available."""

    def __init__(self, params: LlmJudgeParams, judge: Judge | None) -> None:
        self._rubric = params.rubric
        self._judge = judge

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Ask the judge; judge failures are recorded as skipped, not as failed answers."""
        if self._judge is None:
            return GradeResult.skip(NO_JUDGE_REASON)
        try:
            return await self._judge.judge(
                JudgeRequest(case=case, answer=answer, rubric=self._rubric)
            )
        except JudgeError as exc:
            logger.warning("judge failed for case %s: %s", case.id, exc)
            return GradeResult.skip(f"judge error: {exc}")


def llm_judge_factory(judge: Judge | None) -> GraderFactory:
    """Return a factory that binds the (optional) judge into each LlmJudgeGrader."""

    def build(spec: GraderSpec) -> LlmJudgeGrader:
        return LlmJudgeGrader(parse_params(LlmJudgeParams, spec), judge)

    return build
