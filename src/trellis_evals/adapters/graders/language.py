"""language_is grader: checks the answer's script (Devanagari vs Latin)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from trellis_evals.adapters.graders._params import GraderParams, parse_params
from trellis_evals.domain.models import GradeResult, GraderSpec, TestCase

DEVANAGARI_RANGE = (0x0900, 0x097F)


class Script(StrEnum):
    """Writing systems the grader can distinguish."""

    DEVANAGARI = "devanagari"
    LATIN = "latin"


def script_counts(text: str) -> dict[Script, int]:
    """Count letters per script; digits, punctuation and other scripts are ignored."""
    counts = {Script.DEVANAGARI: 0, Script.LATIN: 0}
    low, high = DEVANAGARI_RANGE
    for char in text:
        if low <= ord(char) <= high:
            counts[Script.DEVANAGARI] += 1
        elif char.isascii() and char.isalpha():
            counts[Script.LATIN] += 1
    return counts


class LanguageIsParams(GraderParams):
    """Expected script and the minimum share of letters that must be in it."""

    script: Script
    min_ratio: float = Field(default=0.8, ge=0.0, le=1.0)


class LanguageIsGrader:
    """Passes when enough of the answer's letters are in the expected script.

    Hinglish is checked as Latin script; telling it apart from English needs a judge.
    """

    def __init__(self, params: LanguageIsParams) -> None:
        self._params = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> LanguageIsGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(LanguageIsParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Score = share of letters in the expected script."""
        counts = script_counts(answer)
        letters = sum(counts.values())
        if letters == 0:
            return GradeResult.fail("answer contains no letters")
        ratio = counts[self._params.script] / letters
        reason = f"{ratio:.0%} of letters are {self._params.script.value}"
        if ratio >= self._params.min_ratio:
            return GradeResult.ok(reason, score=ratio)
        return GradeResult.fail(f"{reason} (need {self._params.min_ratio:.0%})", score=ratio)
