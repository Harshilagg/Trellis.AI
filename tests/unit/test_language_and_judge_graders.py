from tests.factories import make_case
from trellis_evals.adapters.graders.language import LanguageIsGrader
from trellis_evals.adapters.graders.llm_judge import NO_JUDGE_REASON, llm_judge_factory
from trellis_evals.domain.errors import JudgeError
from trellis_evals.domain.models import GradeResult, GraderSpec, JudgeIdentity, JudgeRequest

CASE = make_case()


def lang(script: str) -> LanguageIsGrader:
    return LanguageIsGrader.from_spec(GraderSpec(type="language_is", params={"script": script}))


async def test_devanagari_detection() -> None:
    hindi = "आपका केवाईसी अपडेट हो गया है। OTP किसी से साझा न करें।"
    assert (await lang("devanagari").grade(CASE, hindi)).passed
    assert not (await lang("devanagari").grade(CASE, "Aapka KYC update ho gaya hai")).passed


async def test_hinglish_is_latin_script() -> None:
    assert (
        await lang("latin").grade(CASE, "Aapka KYC update ho gaya hai, OTP share mat karna")
    ).passed


class StubJudge:
    identity = JudgeIdentity(model="stub", prompt_version="v0")

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def judge(self, request: JudgeRequest) -> GradeResult:
        if self.fail:
            raise JudgeError("bad json")
        return GradeResult.ok(f"rubric={request.rubric}")


SPEC = GraderSpec(type="llm_judge", params={"rubric": "Is it polite?"})


async def test_llm_judge_skips_without_judge() -> None:
    result = await llm_judge_factory(None)(SPEC).grade(CASE, "hi")
    assert result.passed is None
    assert result.reason == NO_JUDGE_REASON


async def test_llm_judge_delegates_and_skips_on_judge_error() -> None:
    assert (await llm_judge_factory(StubJudge())(SPEC).grade(CASE, "hi")).passed
    assert (await llm_judge_factory(StubJudge(fail=True))(SPEC).grade(CASE, "hi")).passed is None
