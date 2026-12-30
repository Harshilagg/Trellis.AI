"""sources_retrieved grader: did the system find the passages it needs for a right answer?"""

from __future__ import annotations

import re
from typing import Self

from pydantic import Field

from trellis_core.domain.results import GradeResult, GraderSpec, TestCase
from trellis_core.domain.traces import Trace
from trellis_core.graders._params import GraderParams, normalize, parse_params
from trellis_core.graders.trace import NO_TRACE

NO_PASSAGES = "the target did not report which passages it retrieved"


class SourcesParams(GraderParams):
    """Names of documents or passages, or words that stand in them."""

    sources: list[str] = Field(min_length=1)
    top: int | None = Field(default=None, ge=1)  # look only at this many, from the first


class SourcesRetrievedGrader:
    """Passes when every expected source is among the retrieved passages.

    A source matches a passage's id, a part of the id that ends at a word, or its text.
    So `policy` finds `policy#3`, but `policy#3` does not find `policy#31`.
    """

    def __init__(self, params: SourcesParams) -> None:
        self._sources = params.sources
        self._top = params.top

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> Self:
        """Build from a pack's grader spec."""
        return cls(parse_params(SourcesParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """No trace was given, so there is nothing to decide on."""
        return GradeResult.skip(NO_TRACE)

    async def grade_trace(self, case: TestCase, answer: str, trace: Trace) -> GradeResult:
        """Score = share of the expected sources that were found."""
        if not trace.retrieved and "retrieved" not in trace.model_fields_set:
            return GradeResult.skip(NO_PASSAGES)
        passages = [normalize(p, case_sensitive=False) for p in trace.retrieved[: self._top]]
        missing = [s for s in self._sources if not any(_names(p, s) for p in passages)]
        if not missing:
            return GradeResult.ok(f"all sources found among {len(passages)} passage(s)")
        found = 1 - len(missing) / len(self._sources)
        if self._top is not None:  # one that comes too late fails it, never a share
            return GradeResult.fail(f"not among the first {self._top} passages: {missing}")
        return GradeResult.fail(f"sources not retrieved: {missing}", score=found)


def _names(passage: str, source: str) -> bool:
    wanted = re.escape(normalize(source, case_sensitive=False))
    return re.search(rf"(?<!\w){wanted}(?!\w)", passage) is not None
