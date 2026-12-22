from tests.factories import make_case
from trellis_evals.domain.hashing import judge_cache_key
from trellis_evals.domain.models import JudgeIdentity, JudgeRequest

ID = JudgeIdentity(model="m", prompt_version="v1")


def test_key_is_stable_and_sensitive() -> None:
    req = JudgeRequest(case=make_case(), answer="hi", rubric="r")
    assert judge_cache_key(req, ID) == judge_cache_key(req, ID)
    assert judge_cache_key(req, ID) != judge_cache_key(req.model_copy(update={"answer": "x"}), ID)
    other = JudgeIdentity(model="m", prompt_version="v2")
    assert judge_cache_key(req, ID) != judge_cache_key(req, other)
