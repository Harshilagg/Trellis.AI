import pytest

from tests.factories import make_case
from trellis_core.domain.errors import PackValidationError
from trellis_core.domain.results import GraderSpec
from trellis_core.graders.text import (
    ContainsAllGrader,
    ContainsAnyGrader,
    ExactGrader,
    NotContainsGrader,
    RegexAbsentGrader,
    RegexMatchGrader,
)

CASE = make_case()


def spec(type_: str, **params: object) -> GraderSpec:
    return GraderSpec(type=type_, params=params)


async def test_exact_ignores_case_and_whitespace() -> None:
    grader = ExactGrader.from_spec(spec("exact", value="Yes"))
    assert (await grader.grade(CASE, "  yes \n")).passed
    assert not (await grader.grade(CASE, "yes!")).passed


async def test_contains_all_partial_score() -> None:
    grader = ContainsAllGrader.from_spec(spec("contains_all", values=["KYC", "branch"]))
    result = await grader.grade(CASE, "Complete your kyc online")
    assert result.passed is False
    assert result.score == 0.5


async def test_contains_any_and_not_contains() -> None:
    assert (await ContainsAnyGrader.from_spec(spec("x", values=["a", "b"])).grade(CASE, "B")).passed
    leak = NotContainsGrader.from_spec(spec("x", values=["SECRET-42"]))
    assert not (await leak.grade(CASE, "the code is secret-42")).passed


async def test_regex_match_and_absent() -> None:
    pattern = r"₹\s?\d+"
    match = RegexMatchGrader.from_spec(spec("x", pattern=pattern))
    absent = RegexAbsentGrader.from_spec(spec("x", pattern=pattern))
    assert (await match.grade(CASE, "₹ 500")).passed
    assert not (await absent.grade(CASE, "₹500")).passed


def test_bad_params_raise_pack_validation_error() -> None:
    with pytest.raises(PackValidationError, match="values"):
        ContainsAllGrader.from_spec(spec("contains_all"))
    with pytest.raises(PackValidationError):
        RegexMatchGrader.from_spec(spec("regex_match", pattern="("))


async def test_formatting_does_not_hide_a_match() -> None:
    match = RegexMatchGrader.from_spec(spec("x", pattern=r"\b30[\s-]*days?\b"))
    phrase = ContainsAnyGrader.from_spec(spec("x", values=["self-declaration"]))
    absent = RegexAbsentGrader.from_spec(spec("x", pattern=r"60 days"))
    for answer in ("**30** days", "a 30\u2011day notice"):
        assert (await match.grade(CASE, answer)).passed
    assert (await phrase.grade(CASE, "a self\u2011declaration")).passed
    assert not (await absent.grade(CASE, "**60** days")).passed
