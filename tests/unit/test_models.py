import pytest
from pydantic import ValidationError

from tests.factories import make_case, make_result
from trellis_evals.domain.enums import Role, Verdict
from trellis_evals.domain.models import GradeResult, Message, TestPack


def test_messages_prepend_system_prompt() -> None:
    case = make_case(system="Be brief.")
    assert [m.role for m in case.messages()] == [Role.SYSTEM, Role.USER]


def test_multi_turn_input_is_preserved() -> None:
    turns = [Message(role=Role.USER, content="hi"), Message(role=Role.ASSISTANT, content="yo")]
    case = make_case(input=turns)  # type: ignore[arg-type]
    assert case.messages() == turns


def test_pack_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        TestPack(name="p", cases=[make_case("a"), make_case("a")])


def test_models_are_frozen() -> None:
    case = make_case()
    with pytest.raises(ValidationError):
        case.id = "other"  # type: ignore[misc]


def test_grade_score_bounds() -> None:
    with pytest.raises(ValidationError):
        GradeResult(passed=True, score=1.5)


@pytest.mark.parametrize(
    ("passed", "error", "expected"),
    [
        (True, None, Verdict.PASSED),
        (False, None, Verdict.FAILED),
        (None, None, Verdict.SKIPPED),
        (True, "boom", Verdict.ERROR),
    ],
)
def test_case_verdict(passed: bool | None, error: str | None, expected: Verdict) -> None:
    assert make_result(passed=passed, error=error).verdict is expected
