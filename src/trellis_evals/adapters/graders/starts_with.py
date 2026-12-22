"""starts_with grader: the answer must begin with a given prefix (e.g. a required greeting)."""

from __future__ import annotations

from pydantic import Field

from trellis_evals.adapters.graders._params import GraderParams, normalize, parse_params
from trellis_evals.domain.models import GradeResult, GraderSpec, TestCase


class StartsWithParams(GraderParams):
    """The required prefix and whether case matters."""

    prefix: str = Field(min_length=1)
    case_sensitive: bool = False


class StartsWithGrader:
    """Passes when the answer (ignoring leading whitespace) starts with the prefix."""

    def __init__(self, params: StartsWithParams) -> None:
        self._params = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> StartsWithGrader:
        """Build from a pack's grader spec."""
        return cls(parse_params(StartsWithParams, spec))

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Compare the normalized start of the answer with the normalized prefix."""
        sensitive = self._params.case_sensitive
        if normalize(answer, sensitive).startswith(normalize(self._params.prefix, sensitive)):
            return GradeResult.ok(f"starts with {self._params.prefix!r}")
        return GradeResult.fail(f"does not start with {self._params.prefix!r}")
