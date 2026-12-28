"""Golden hashes: if one changes, stored cross-check answers, grades or judge verdicts are
silently thrown away (days of free quota). Change a value here only on purpose."""

import json
from pathlib import Path

from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.hashing import judge_cache_key
from trellis_core.domain.results import JudgeIdentity, JudgeRequest
from trellis_data.quality.crosscheck import fingerprint, graders_hash

# A frozen copy of 30 public cases. Never regenerate it: editing real cases must not change this.
SAMPLE = Path(__file__).parents[1] / "fixtures" / "golden_hash_cases.jsonl"


def _cases() -> list[TestCase]:
    lines = SAMPLE.read_text("utf-8").splitlines()
    return [TestCase.model_validate(json.loads(line)) for line in lines if line.strip()]


def test_question_and_grader_hashes_are_stable() -> None:
    questions = [fingerprint(c.input) for c in _cases()]
    graders = [graders_hash(c.graders) for c in _cases()]
    assert len(questions) == 30
    assert fingerprint(questions) == "57531832c3c7"
    assert fingerprint(graders) == "98fe45da512e"


def test_judge_cache_keys_are_stable() -> None:
    identity = JudgeIdentity(model="m", prompt_version="judge_v1")
    keys = [
        judge_cache_key(JudgeRequest(case=c, answer="a", rubric="r"), identity) for c in _cases()
    ]
    assert fingerprint(keys) == "7e2b5b08b3eb"


def test_grader_spec_hash_literal() -> None:
    spec = GraderSpec(type="contains_any", params={"values": ["₹100", "KFS"]})
    assert graders_hash([spec]) == "488f81ebbe29"
