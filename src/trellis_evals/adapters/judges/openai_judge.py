"""LLM judge using a fixed, versioned prompt and strict JSON output; retries on bad JSON."""

from __future__ import annotations

import json
import logging
from importlib import resources

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from trellis_evals.domain.enums import Role
from trellis_evals.domain.errors import JudgeError, TargetError
from trellis_evals.domain.models import (
    GradeResult,
    JudgeIdentity,
    JudgeRequest,
    Message,
    TargetRequest,
)
from trellis_evals.domain.ports import Target

logger = logging.getLogger(__name__)

PROMPT_VERSION = "judge_v1"
CORRECTION = (
    'Your previous reply was not valid. Reply with ONLY {"passed": bool, "score": 0-1, '
    '"reason": str}.'
)


def load_prompt(version: str = PROMPT_VERSION) -> str:
    """Read a versioned judge prompt shipped with the package."""
    return (
        resources.files("trellis_evals.adapters.judges.prompts")
        .joinpath(f"{version}.txt")
        .read_text("utf-8")
    )


class JudgeVerdict(BaseModel):
    """Strict schema the judge's reply must satisfy."""

    model_config = ConfigDict(extra="forbid", strict=True)

    passed: bool
    score: float = Field(ge=0, le=1)
    reason: str = Field(min_length=1)


def parse_verdict(text: str) -> GradeResult:
    """Parse strict JSON into a GradeResult; raise ValueError if it doesn't conform."""
    cleaned = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        verdict = JudgeVerdict.model_validate_json(cleaned.strip())
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
    return GradeResult(passed=verdict.passed, score=verdict.score, reason=verdict.reason)


class OpenAIJudge:
    """Judge that talks to an OpenAI-compatible model through the Target port."""

    def __init__(
        self, llm: Target, model: str, prompt_version: str = PROMPT_VERSION, max_attempts: int = 3
    ) -> None:
        self._llm = llm
        self._identity = JudgeIdentity(model=model, prompt_version=prompt_version)
        self._prompt = load_prompt(prompt_version)
        self._max_attempts = max(1, max_attempts)

    @property
    def identity(self) -> JudgeIdentity:
        """Judge model + prompt version."""
        return self._identity

    def _messages(self, request: JudgeRequest) -> list[Message]:
        payload = {
            "input": request.case.input_text(),
            "context": request.case.context,
            "answer": request.answer,
            "rubric": request.rubric,
        }
        return [
            Message(role=Role.SYSTEM, content=self._prompt),
            Message(role=Role.USER, content=json.dumps(payload, ensure_ascii=False)),
        ]

    async def judge(self, request: JudgeRequest) -> GradeResult:
        """Ask the model; on malformed JSON, append a correction and retry."""
        messages = self._messages(request)
        for attempt in range(1, self._max_attempts + 1):
            reply = await self._ask(request.case.id, messages)
            try:
                return parse_verdict(reply)
            except ValueError:
                logger.info("judge returned bad JSON for %s (attempt %d)", request.case.id, attempt)
                messages = [
                    *messages,
                    Message(role=Role.ASSISTANT, content=reply),
                    Message(role=Role.USER, content=CORRECTION),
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
