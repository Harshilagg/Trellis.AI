"""Core immutable domain models: test cases, grading, target I/O and case results."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from trellis_core.domain.cases import (
    Frozen,
    GraderSpec,
    Message,
    Provenance,
    TestCase,
    TestPack,
    ToolSpec,
)
from trellis_core.domain.enums import Category, CheckCategory, Verdict
from trellis_core.domain.traces import Trace

__all__ = [
    "SESSION_KEY",
    "CaseKey",
    "CaseResult",
    "Frozen",
    "GradeResult",
    "GraderOutcome",
    "GraderSpec",
    "HumanLabel",
    "JudgeIdentity",
    "JudgeRequest",
    "Message",
    "Provenance",
    "TargetRequest",
    "TargetResponse",
    "TestCase",
    "TestPack",
    "TokenUsage",
    "ToolSpec",
]


SESSION_KEY = "session_id"  # request metadata: the same value in every turn of a conversation
JUDGE_ERROR_PREFIX = "judge error"  # start of the reason when a judge call failed


class PointResult(Frozen):
    """What a judge said about one point. passed=None means it could not tell."""

    point: str
    category: CheckCategory
    required: bool = True
    passed: bool | None
    reason: str = ""


class ClaimResult(Frozen):
    """One claim an AI grader answered, after code looked up its quote. passed=None: unclear."""

    claim: str
    passed: bool | None
    evidence: str = ""  # quoted word for word, unless `note` says otherwise
    source: str = ""  # where the quote stands, for people
    note: str = ""


class GradeResult(Frozen):
    """A grader's verdict. passed=None means skipped (excluded from pass rates)."""

    passed: bool | None
    score: float = Field(ge=0.0, le=1.0)
    reason: str = ""
    points: list[PointResult] | None = None  # from a judge that was asked point by point
    claims: list[ClaimResult] | None = None  # from one that was asked claim by claim

    @model_serializer(mode="wrap")
    def _omit_default(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Write these only when there are any, so files of other results stay the same."""
        data: dict[str, Any] = handler(self)
        if self.points is None:
            data.pop("points", None)
        if self.claims is None:
            data.pop("claims", None)
        return data

    @classmethod
    def ok(cls, reason: str = "", score: float = 1.0) -> GradeResult:
        """Build a passing result."""
        return cls(passed=True, score=score, reason=reason)

    @classmethod
    def fail(cls, reason: str, score: float = 0.0) -> GradeResult:
        """Build a failing result."""
        return cls(passed=False, score=score, reason=reason)

    @classmethod
    def skip(cls, reason: str) -> GradeResult:
        """Build a skipped result (e.g. no judge configured)."""
        return cls(passed=None, score=0.0, reason=reason)


class GraderOutcome(Frozen):
    """A GradeResult tagged with the grader type that produced it."""

    grader: str
    result: GradeResult
    optional: bool = False  # reported, but never decides the verdict
    check: str = ""  # the ready-made check it belongs to, if it isn't one of the case's own


class TokenUsage(Frozen):
    """Token counts for one request."""

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class TargetRequest(Frozen):
    """Everything a target needs to answer one case."""

    case_id: str
    messages: list[Message]
    context: list[str] = Field(default_factory=list)
    tools: list[ToolSpec] | None = None
    metadata: dict[str, str] | None = None


class TargetResponse(Frozen):
    """A target's answer plus token usage if the target reports it."""

    text: str
    usage: TokenUsage | None = None
    raw: dict[str, Any] | None = None
    trace: Trace | None = None  # what an agent did, if it reports it


class JudgeIdentity(Frozen):
    """Which judge model and prompt version produced a verdict (cache key input)."""

    model: str
    prompt_version: str


class JudgeRequest(Frozen):
    """Input for an LLM judge: the case, the answer, and a rubric or separate points."""

    case: TestCase
    answer: str
    rubric: str = ""
    points: list[str] = Field(default_factory=list)  # each gets its own verdict


class CaseResult(Frozen):
    """Outcome of running one case against one target for one repeat."""

    case_id: str
    category: Category
    target: str
    repeat: int = Field(ge=0)
    answer: str | None = None
    error: str | None = None
    unavailable: bool = False  # the error means the target could not be reached or was too busy
    latency_ms: float = 0.0
    usage: TokenUsage = Field(default_factory=TokenUsage)
    cost_usd: float | None = None
    grades: list[GraderOutcome] = Field(default_factory=list)
    trace: Trace | None = None
    transcript: list[Message] | None = None  # the whole conversation, for multi-turn cases
    started_at: datetime

    @model_validator(mode="after")
    def _answer_or_error(self) -> CaseResult:
        if (self.answer is None) == (self.error is None):
            raise ValueError("exactly one of answer or error must be set")
        return self

    @property
    def key(self) -> CaseKey:
        """Identity of this result within a run (used for resume)."""
        return CaseKey(case_id=self.case_id, target=self.target, repeat=self.repeat)

    @property
    def awaiting_judge(self) -> bool:
        """A required judge call failed (outage), so its verdict is still missing."""
        return any(
            g.result.passed is None
            and not g.optional
            and g.result.reason.startswith(JUDGE_ERROR_PREFIX)
            for g in self.grades
        )

    @property
    def awaiting_check(self) -> bool:
        """The AI grader could not be asked for a ready-made check, whether it counts or not."""
        return any(
            g.check and g.result.passed is None and g.result.reason.startswith(JUDGE_ERROR_PREFIX)
            for g in self.grades
        )

    @property
    def unsure(self) -> bool:
        """A judge read the answer, but could not decide a required point."""
        return any(
            g.result.passed is None and not g.optional and g.result.points for g in self.grades
        )

    @property
    def verdict(self) -> Verdict:
        """Errors and any failing required grader fail the case; all-skipped means skipped.

        An unavailable target is not an error of its answers: that case is not answered.
        A case that has not failed but awaits its judge, or left it unsure, is never passed.
        A ready-made check can fail a case, but not pass one whose own checks decided nothing.
        """
        if self.error is not None:
            return Verdict.NOT_ANSWERED if self.unavailable else Verdict.ERROR
        decided = [g for g in self.grades if g.result.passed is not None and not g.optional]
        if any(g.result.passed is False for g in decided):
            return Verdict.FAILED
        if all(g.check for g in decided):
            return Verdict.SKIPPED
        return Verdict.SKIPPED if self.awaiting_judge or self.unsure else Verdict.PASSED

    def failed_grades(self) -> list[GraderOutcome]:
        """Return only the required graders that explicitly failed."""
        return [g for g in self.grades if g.result.passed is False and not g.optional]


class CaseKey(Frozen):
    """(case, target, repeat) triple that uniquely identifies a CaseResult."""

    case_id: str
    target: str
    repeat: int


class HumanLabel(Frozen):
    """A human pass/fail judgement for one case answer, used to calibrate the judge."""

    case_id: str
    target: str
    repeat: int = 0
    passed: bool
