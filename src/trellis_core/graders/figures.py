"""figures_grounded grader: is every figure in the answer in what the system was given?"""

from __future__ import annotations

from typing import Self

from trellis_core.domain.results import GradeResult, GraderSpec, TestCase
from trellis_core.domain.traces import Trace
from trellis_core.graders._given import (
    has_hidden_result,
    is_only_a_name,
    passages_of,
    results_of,
    said_by_user,
)
from trellis_core.graders._numbers import figures, found_in
from trellis_core.graders._params import GraderParams, parse_params

MOST_SHOWN = 5
NO_SOURCE = "nothing to check against: no passages, tool results or reference passage"
NOT_FOUND = "not in the passages, tool results, reference or question: "


class FiguresParams(GraderParams):
    """Nothing to set."""


class FiguresGroundedGrader:
    """Passes when every amount, percentage, date and time of the answer stands in a source.

    It compares, and does not calculate: a total the system worked out is reported as not found.
    """

    def __init__(self, params: FiguresParams) -> None:
        self._p = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> Self:
        """Build from a pack's grader spec."""
        return cls(parse_params(FiguresParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Without a trace only the case's own passages are left to check against."""
        return self._decide(case, answer, None)

    async def grade_trace(self, case: TestCase, answer: str, trace: Trace) -> GradeResult:
        """Check against what the system found too."""
        return self._decide(case, answer, trace)

    def _decide(self, case: TestCase, answer: str, trace: Trace | None) -> GradeResult:
        said = figures(answer)
        if not said:
            return GradeResult.skip("the answer has no figures")
        passages = passages_of(case, trace)
        texts = [p for p in passages if not _is_a_name(p)]
        results = results_of(trace) if trace else []
        if not texts and not results:
            names = "; only the names of passages were shared" if passages else ""
            return GradeResult.skip(NO_SOURCE + names)
        sources = [f for text in (*texts, *results, said_by_user(case)) for f in figures(text)]
        missing = list(dict.fromkeys(f.text for f in said if not found_in(f, sources)))
        if not missing:
            return GradeResult.ok(f"{_count(len(said))} found in the sources")
        shown = ", ".join(missing[:MOST_SHOWN])
        if len(missing) > MOST_SHOWN:
            shown += f" and {len(missing) - MOST_SHOWN} more"
        if trace is None or not trace.model_fields_set & {"retrieved", "tool_calls"}:
            # it may have read them somewhere we can't see
            return GradeResult.skip(f"the target did not share its sources, so unclear: {shown}")
        if len(texts) < len(passages):
            return GradeResult.skip(f"some passages were shared by name only, so unclear: {shown}")
        if has_hidden_result(trace):
            return GradeResult.skip(f"a tool's result was not shared, so unclear: {shown}")
        return GradeResult.fail(NOT_FOUND + shown)


def _is_a_name(passage: str) -> bool:
    return is_only_a_name(passage) and not figures(passage)


def _count(n: int) -> str:
    return "the only figure was" if n == 1 else f"all {n} figures were"
