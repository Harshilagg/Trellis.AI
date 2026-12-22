import pytest

from tests.factories import make_case
from trellis_evals.adapters.graders.starts_with import StartsWithGrader
from trellis_evals.domain.errors import PackValidationError
from trellis_evals.domain.models import GraderSpec


def grader(**params: object) -> StartsWithGrader:
    return StartsWithGrader.from_spec(GraderSpec(type="starts_with", params=params))


async def test_passes_on_prefix_ignoring_case_and_leading_space() -> None:
    assert (await grader(prefix="Namaste").grade(make_case(), "  namaste! How can I help?")).passed


async def test_fails_when_prefix_missing_or_case_differs() -> None:
    assert not (await grader(prefix="Namaste").grade(make_case(), "Hello")).passed
    strict = grader(prefix="Namaste", case_sensitive=True)
    assert not (await strict.grade(make_case(), "namaste")).passed


def test_empty_prefix_is_rejected() -> None:
    with pytest.raises(PackValidationError):
        grader(prefix="")
