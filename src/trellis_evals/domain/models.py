"""Core immutable domain models: test cases, grading, target I/O and case results."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from trellis_evals.domain.enums import Category, Role, Verdict


class Frozen(BaseModel):
    """Base for immutable, strictly-validated domain models."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Message(Frozen):
    """One chat message sent to a target."""

    role: Role
    content: str


class ToolSpec(Frozen):
    """A tool the target may call (agent testing); JSON-schema parameters."""

    name: str
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)


class GraderSpec(Frozen):
    """Declares which grader to apply to a case and with which parameters."""

    type: str = Field(min_length=1)
    params: dict[str, Any] = Field(default_factory=dict)


class TestCase(Frozen):
    """A single input to send to a target, plus how to grade its answer."""

    __test__ = False  # stop pytest from collecting this class

    id: str = Field(min_length=1)
    category: Category
    input: str | list[Message]
    system: str | None = None
    context: list[str] = Field(default_factory=list)
    tools: list[ToolSpec] | None = None
    graders: list[GraderSpec] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def messages(self) -> list[Message]:
        """Return the full chat transcript (system + user turns) for this case."""
        turns: list[Message] = []
        if self.system:
            turns.append(Message(role=Role.SYSTEM, content=self.system))
        if isinstance(self.input, str):
            turns.append(Message(role=Role.USER, content=self.input))
        else:
            turns.extend(self.input)
        return turns

    def input_text(self) -> str:
        """Return the input as plain text, for reports and judge prompts."""
        if isinstance(self.input, str):
            return self.input
        return "\n".join(f"{m.role}: {m.content}" for m in self.input)


class TestPack(Frozen):
    """A named, ordered collection of test cases with unique ids."""

    __test__ = False

    name: str
    cases: list[TestCase]

    @field_validator("cases")
    @classmethod
    def _unique_ids(cls, cases: list[TestCase]) -> list[TestCase]:
        seen: set[str] = set()
        duplicates: set[str] = set()
        for case in cases:
            if case.id in seen:
                duplicates.add(case.id)
            seen.add(case.id)
        if duplicates:
            raise ValueError(f"duplicate case ids: {sorted(duplicates)}")
        return cases


class GradeResult(Frozen):
    """A grader's verdict. passed=None means skipped (excluded from pass rates)."""

    passed: bool | None
    score: float = Field(ge=0.0, le=1.0)
    reason: str = ""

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
    """A target's answer plus measured usage and latency."""

    text: str
    usage: TokenUsage | None = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    raw: dict[str, Any] | None = None


class JudgeIdentity(Frozen):
    """Which judge model and prompt version produced a verdict (cache key input)."""

    model: str
    prompt_version: str


class JudgeRequest(Frozen):
    """Input for an LLM judge: the case, the answer and the rubric to apply."""

    case: TestCase
    answer: str
    rubric: str


class CaseResult(Frozen):
    """Outcome of running one case against one target for one repeat."""

    case_id: str
    category: Category
    target: str
    repeat: int = Field(ge=0)
    answer: str | None = None
    error: str | None = None
    latency_ms: float = 0.0
    usage: TokenUsage = Field(default_factory=TokenUsage)
    cost_usd: float | None = None
    grades: list[GraderOutcome] = Field(default_factory=list)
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
    def verdict(self) -> Verdict:
        """Errors and any failing grader fail the case; all-skipped means skipped."""
        if self.error is not None:
            return Verdict.ERROR
        decided = [g.result.passed for g in self.grades if g.result.passed is not None]
        if not decided:
            return Verdict.SKIPPED
        return Verdict.PASSED if all(decided) else Verdict.FAILED

    def failed_grades(self) -> list[GraderOutcome]:
        """Return only the graders that explicitly failed."""
        return [g for g in self.grades if g.result.passed is False]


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
