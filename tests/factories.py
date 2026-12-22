"""Small builders shared by tests so each test states only what matters to it."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from trellis_evals.domain.enums import Category
from trellis_evals.domain.models import (
    CaseResult,
    GradeResult,
    GraderOutcome,
    GraderSpec,
    TestCase,
    TokenUsage,
)

FIXED_TIME = datetime(2026, 1, 1, tzinfo=UTC)


def make_case(
    case_id: str = "c1",
    category: Category = Category.FORMAT_FOLLOWING,
    input: str = "Say hello",
    graders: list[GraderSpec] | None = None,
    **extra: Any,
) -> TestCase:
    """Build a TestCase with sensible defaults."""
    return TestCase(
        id=case_id,
        category=category,
        input=input,
        graders=graders or [GraderSpec(type="contains_any", params={"values": ["hello"]})],
        **extra,
    )


def make_result(
    case_id: str = "c1",
    target: str = "t",
    passed: bool | None = True,
    repeat: int = 0,
    category: Category = Category.FORMAT_FOLLOWING,
    error: str | None = None,
    latency_ms: float = 100.0,
    cost_usd: float | None = None,
) -> CaseResult:
    """Build a CaseResult with one grade of the given verdict."""
    grade = GradeResult(passed=passed, score=1.0 if passed else 0.0, reason="")
    return CaseResult(
        case_id=case_id,
        category=category,
        target=target,
        repeat=repeat,
        answer=None if error else "answer",
        error=error,
        latency_ms=latency_ms,
        usage=TokenUsage(input_tokens=10, output_tokens=5),
        cost_usd=cost_usd,
        grades=[] if error else [GraderOutcome(grader="g", result=grade)],
        started_at=FIXED_TIME,
    )
