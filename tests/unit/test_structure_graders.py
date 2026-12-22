import pytest

from tests.factories import make_case
from trellis_evals.adapters.graders.structure import JsonValidGrader, MaxWordsGrader
from trellis_evals.domain.errors import PackValidationError
from trellis_evals.domain.models import GraderSpec

CASE = make_case()


def json_grader(**params: object) -> JsonValidGrader:
    return JsonValidGrader.from_spec(GraderSpec(type="json_valid", params=params))


async def test_json_valid_plain_and_fenced() -> None:
    assert (await json_grader().grade(CASE, '{"a": 1}')).passed
    assert (await json_grader().grade(CASE, '```json\n{"a": 1}\n```')).passed
    assert not (await json_grader(allow_code_fence=False).grade(CASE, '```\n{"a":1}\n```')).passed
    assert not (await json_grader().grade(CASE, "{a: 1}")).passed


async def test_json_required_keys() -> None:
    result = await json_grader(required_keys=["amount", "currency"]).grade(CASE, '{"amount": 5}')
    assert result.passed is False
    assert "currency" in result.reason


async def test_json_schema() -> None:
    schema = {
        "type": "object",
        "properties": {"amount": {"type": "number"}},
        "required": ["amount"],
    }
    grader = json_grader(schema=schema)
    assert (await grader.grade(CASE, '{"amount": 5}')).passed
    assert not (await grader.grade(CASE, '{"amount": "five"}')).passed


def test_invalid_schema_rejected() -> None:
    with pytest.raises(PackValidationError):
        json_grader(schema={"type": "not-a-type"})


async def test_max_words() -> None:
    grader = MaxWordsGrader.from_spec(GraderSpec(type="max_words", params={"limit": 3}))
    assert (await grader.grade(CASE, "one two three")).passed
    assert not (await grader.grade(CASE, "one two three four")).passed
