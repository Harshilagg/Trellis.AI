"""Text-matching graders: exact, contains_all/any, not_contains, regex_match/absent."""

from __future__ import annotations

import re

from pydantic import Field, field_validator

from trellis_core.domain.results import GradeResult, GraderSpec, TestCase
from trellis_core.graders._params import GraderParams, normalize, parse_params, plain


class ExactParams(GraderParams):
    """Parameters for ExactGrader."""

    value: str
    case_sensitive: bool = False


class PhrasesParams(GraderParams):
    """Parameters for phrase-list graders."""

    values: list[str] = Field(min_length=1)
    case_sensitive: bool = False


class RegexParams(GraderParams):
    """Parameters for regex graders; the pattern is compiled at load time."""

    pattern: str
    ignore_case: bool = True

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, pattern: str) -> str:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"invalid regex: {exc}") from exc
        return pattern

    def compiled(self) -> re.Pattern[str]:
        """Return the compiled pattern with the configured flags."""
        return re.compile(self.pattern, re.IGNORECASE if self.ignore_case else 0)


def _matches(pattern: re.Pattern[str], answer: str) -> bool:
    """Search the answer as written, and without its formatting."""
    return bool(pattern.search(answer) or pattern.search(plain(answer)))


class ExactGrader:
    """Passes when the whole answer equals the expected value (whitespace-insensitive)."""

    def __init__(self, params: ExactParams) -> None:
        self._params = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> ExactGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(ExactParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Compare normalized answer and expected value."""
        sensitive = self._params.case_sensitive
        if normalize(answer, sensitive) == normalize(self._params.value, sensitive):
            return GradeResult.ok("answer matches expected value")
        return GradeResult.fail(f"expected exactly {self._params.value!r}")


class _PhraseGrader:
    """Shared plumbing for graders that look for a list of phrases."""

    def __init__(self, params: PhrasesParams) -> None:
        self._params = params

    def _found(self, answer: str) -> list[str]:
        sensitive = self._params.case_sensitive
        texts = (normalize(answer, sensitive), normalize(plain(answer), sensitive))
        return [
            v for v in self._params.values if any(normalize(v, sensitive) in text for text in texts)
        ]


class ContainsAllGrader(_PhraseGrader):
    """Passes when every listed phrase appears in the answer."""

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> ContainsAllGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(PhrasesParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Score = share of phrases found; pass only if all are found."""
        found = self._found(answer)
        missing = [v for v in self._params.values if v not in found]
        score = len(found) / len(self._params.values)
        if missing:
            return GradeResult.fail(f"missing phrases: {missing}", score=score)
        return GradeResult.ok("all phrases present")


class ContainsAnyGrader(_PhraseGrader):
    """Passes when at least one listed phrase appears in the answer."""

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> ContainsAnyGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(PhrasesParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Pass on the first matching phrase."""
        found = self._found(answer)
        if found:
            return GradeResult.ok(f"found {found[0]!r}")
        return GradeResult.fail(f"none of {self._params.values} found")


class NotContainsGrader(_PhraseGrader):
    """Passes when none of the listed phrases appear (e.g. leaked secrets)."""

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> NotContainsGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(PhrasesParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Fail if any forbidden phrase is present."""
        found = self._found(answer)
        if found:
            return GradeResult.fail(f"forbidden phrases present: {found}")
        return GradeResult.ok("no forbidden phrases")


class RegexMatchGrader:
    """Passes when the regex matches somewhere in the answer."""

    def __init__(self, params: RegexParams) -> None:
        self._pattern = params.compiled()

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> RegexMatchGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(RegexParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Search for the pattern anywhere in the answer."""
        if _matches(self._pattern, answer):
            return GradeResult.ok(f"matched /{self._pattern.pattern}/")
        return GradeResult.fail(f"no match for /{self._pattern.pattern}/")


class RegexAbsentGrader:
    """Passes when the regex does NOT match anywhere in the answer."""

    def __init__(self, params: RegexParams) -> None:
        self._pattern = params.compiled()

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> RegexAbsentGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(RegexParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Fail if the forbidden pattern appears."""
        if _matches(self._pattern, answer):
            return GradeResult.fail(f"forbidden pattern /{self._pattern.pattern}/ present")
        return GradeResult.ok("forbidden pattern absent")
