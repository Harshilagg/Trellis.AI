"""llm_judge grader: delegates to a Judge port with a per-case rubric."""

from __future__ import annotations

import logging

from pydantic import Field, model_validator

from trellis_core.domain.enums import CheckCategory
from trellis_core.domain.errors import JudgeError
from trellis_core.domain.results import (
    JUDGE_ERROR_PREFIX,
    GradeResult,
    GraderSpec,
    JudgeRequest,
    PointResult,
    TestCase,
)
from trellis_core.graders._params import GraderParams, parse_params
from trellis_core.ports.evaluation import GraderFactory, Judge

logger = logging.getLogger(__name__)

NO_JUDGE_REASON = "no judge configured"


class JudgePoint(GraderParams):
    """One point the judge decides on its own."""

    point: str = Field(min_length=1)
    category: CheckCategory
    required: bool = True


class LlmJudgeParams(GraderParams):
    """What the judge checks: one rubric with one verdict, or points with a verdict each."""

    rubric: str | None = Field(default=None, min_length=1)
    points: list[JudgePoint] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _one_of_them(self) -> LlmJudgeParams:
        if (self.rubric is None) == (self.points is None):
            raise ValueError("give exactly one of 'rubric' and 'points'")
        return self


class LlmJudgeGrader:
    """Grades with an LLM judge; skips (passed=None) when no judge is available."""

    def __init__(self, params: LlmJudgeParams, judge: Judge | None) -> None:
        self._params = params
        self._judge = judge

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Ask the judge; judge failures are recorded as skipped, not as failed answers."""
        if self._judge is None:
            return GradeResult.skip(NO_JUDGE_REASON)
        try:
            if self._params.points is None:
                rubric = self._params.rubric or ""
                return await self._judge.judge(
                    JudgeRequest(case=case, answer=answer, rubric=rubric)
                )
            asked = [p.point for p in self._params.points]
            said = await self._judge.judge(JudgeRequest(case=case, answer=answer, points=asked))
            return combine(self._params.points, said)
        except JudgeError as exc:
            logger.warning("judge failed for case %s: %s", case.id, exc)
            return GradeResult.skip(f"{JUDGE_ERROR_PREFIX}: {exc}")


def combine(asked: list[JudgePoint], said: GradeResult) -> GradeResult:
    """One result from the points. Only required ones decide, unless there are none."""
    if said.points is None or len(said.points) != len(asked):
        raise JudgeError("the judge did not answer every point")
    points = [
        PointResult(
            point=a.point, category=a.category, required=a.required,
            passed=s.passed, reason=s.reason,
        )
        for a, s in zip(asked, said.points, strict=True)
    ]  # fmt: skip
    deciding = [p for p in points if p.required] or points
    missed = [p for p in deciding if p.passed is False]
    unsure = [p for p in deciding if p.passed is None]
    score = sum(p.passed is True for p in deciding) / len(deciding)
    passed = False if missed else None if unsure else True
    reason = "; ".join(p.reason or p.point for p in missed or unsure) or "every point holds"
    if unsure and not missed:
        reason = f"the judge could not tell: {reason}"
    return GradeResult(passed=passed, score=score, reason=reason, points=points)


def llm_judge_factory(judge: Judge | None) -> GraderFactory:
    """Return a factory that binds the (optional) judge into each LlmJudgeGrader."""

    def build(spec: GraderSpec) -> LlmJudgeGrader:
        return LlmJudgeGrader(parse_params(LlmJudgeParams, spec), judge)

    return build
