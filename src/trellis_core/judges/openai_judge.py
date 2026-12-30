"""LLM judge using a fixed, versioned prompt and strict JSON output; retries on bad JSON."""

from __future__ import annotations

import json
import logging
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from trellis_core.domain.enums import CheckCategory, Role
from trellis_core.domain.errors import JudgeError, TargetError
from trellis_core.domain.results import (
    GradeResult,
    JudgeIdentity,
    JudgeRequest,
    Message,
    PointResult,
    TargetRequest,
)
from trellis_core.ports.evaluation import Target

logger = logging.getLogger(__name__)

PROMPT_VERSION = "judge_v1"
POINTS_VERSION = "judge_points_v1"  # one verdict for each point
CORRECTION = (
    'Your previous reply was not valid. Reply with ONLY {"passed": bool, "score": 0-1, '
    '"reason": str}.'
)
POINTS_CORRECTION = (
    'Your previous reply was not valid. Reply with ONLY {"points": [{"n": 1, "result": '
    '"pass" or "fail" or "unsure", "reason": str}]}, with every point exactly once.'
)


def load_prompt(version: str = PROMPT_VERSION) -> str:
    """Read a versioned judge prompt shipped with the package."""
    return (
        resources.files("trellis_core.judges.prompts").joinpath(f"{version}.txt").read_text("utf-8")
    )


class JudgeVerdict(BaseModel):
    """Strict schema the judge's reply must satisfy."""

    model_config = ConfigDict(extra="forbid", strict=True)

    passed: bool
    score: float = Field(ge=0, le=1)
    reason: str = Field(min_length=1)


def _bare(text: str) -> str:
    """Without the code fences some models add."""
    cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    return cleaned.strip()


def parse_verdict(text: str) -> GradeResult:
    """Parse strict JSON into a GradeResult; raise ValueError if it doesn't conform."""
    try:
        verdict = JudgeVerdict.model_validate_json(_bare(text))
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
    return GradeResult(passed=verdict.passed, score=verdict.score, reason=verdict.reason)


class PointVerdict(BaseModel):
    """The verdict on one numbered point."""

    model_config = ConfigDict(extra="forbid", strict=True)

    n: int
    result: Literal["pass", "fail", "unsure"]
    reason: str = ""


class PointVerdicts(BaseModel):
    """Strict schema of a reply about points."""

    model_config = ConfigDict(extra="forbid", strict=True)

    points: list[PointVerdict]


def parse_points(text: str, points: list[str]) -> GradeResult:
    """One result per point, in the order asked; ValueError unless each was answered once.

    The category here is a placeholder: only the grader knows it.
    """
    try:
        said = PointVerdicts.model_validate_json(_bare(text)).points
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
    if sorted(p.n for p in said) != list(range(1, len(points) + 1)):
        raise ValueError("not every point was answered exactly once")
    outcome = {"pass": True, "fail": False, "unsure": None}
    results = [
        PointResult(
            point=points[p.n - 1], category=CheckCategory.COMPLETENESS,
            passed=outcome[p.result], reason=p.reason,
        )
        for p in sorted(said, key=lambda p: p.n)
    ]  # fmt: skip
    passed = sum(p.passed is True for p in results)
    return GradeResult(passed=passed == len(results), score=passed / len(results), points=results)


class OpenAIJudge:
    """Judge that talks to an OpenAI-compatible model through the Target port."""

    def __init__(
        self, llm: Target, model: str, prompt_version: str = PROMPT_VERSION, max_attempts: int = 3
    ) -> None:
        self._llm = llm
        self._identity = JudgeIdentity(model=model, prompt_version=prompt_version)
        self._prompt = load_prompt(prompt_version)
        self._points_prompt = load_prompt(POINTS_VERSION)
        self._max_attempts = max(1, max_attempts)

    @property
    def identity(self) -> JudgeIdentity:
        """Judge model + prompt version."""
        return self._identity

    def _messages(self, request: JudgeRequest) -> list[Message]:
        payload: dict[str, object] = {
            "input": request.case.input_text(),
            "context": request.case.context,
            "answer": request.answer,
        }
        if request.points:
            payload["points"] = [{"n": n, "point": p} for n, p in enumerate(request.points, 1)]
        else:
            payload["rubric"] = request.rubric
        prompt = self._points_prompt if request.points else self._prompt
        return [
            Message(role=Role.SYSTEM, content=prompt),
            Message(role=Role.USER, content=json.dumps(payload, ensure_ascii=False)),
        ]

    async def judge(self, request: JudgeRequest) -> GradeResult:
        """Ask the model; on malformed JSON, append a correction and retry."""
        messages = self._messages(request)
        correction = POINTS_CORRECTION if request.points else CORRECTION
        for attempt in range(1, self._max_attempts + 1):
            reply = await self._ask(request.case.id, messages)
            try:
                if request.points:
                    return parse_points(reply, request.points)
                return parse_verdict(reply)
            except ValueError:
                logger.info("judge returned bad JSON for %s (attempt %d)", request.case.id, attempt)
                messages = [
                    *messages,
                    Message(role=Role.ASSISTANT, content=reply),
                    Message(role=Role.USER, content=correction),
                ]
        raise JudgeError(f"no valid verdict after {self._max_attempts} attempts")

    async def _ask(self, case_id: str, messages: list[Message]) -> str:
        try:
            response = await self._llm.send(
                TargetRequest(case_id=f"judge:{case_id}", messages=messages)
            )
        except TargetError as exc:
            raise JudgeError(f"judge model call failed: {exc}") from exc
        return response.text
