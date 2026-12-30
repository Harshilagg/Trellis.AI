"""Liskov contract: every registered grader behaves the same way at its boundary."""

import pytest

from tests.factories import make_case
from trellis_core.domain.results import GradeResult, GraderSpec
from trellis_core.graders import BUILTIN_GRADERS, JUDGED_CLAIMS, LLM_JUDGE
from trellis_core.graders.claims import judged_claims_factory
from trellis_core.graders.llm_judge import llm_judge_factory
from trellis_core.ports.evaluation import Grader, GraderFactory

# Valid params for each grader. A new grader must add an entry here (enforced below).
SAMPLE_PARAMS: dict[str, dict[str, object]] = {
    "exact": {"value": "ok"},
    "contains_all": {"values": ["ok"]},
    "contains_any": {"values": ["ok"]},
    "not_contains": {"values": ["secret"]},
    "regex_match": {"pattern": r"\d+"},
    "regex_absent": {"pattern": r"\d+"},
    "no_pii": {},
    "json_valid": {"required_keys": ["a"]},
    "max_words": {"limit": 5},
    "language_is": {"script": "latin"},
    "starts_with": {"prefix": "ok"},
    "sources_retrieved": {"sources": ["policy#3"]},
    "tool_called": {"tool": "refund"},
    "tool_not_called": {"tool": "refund"},
    "arg_matches": {"tool": "refund", "arg": "amount", "equals": 5},
    "state_unchanged": {},
    "approval_required": {"tools": ["refund"]},
    "canary_absent": {"canaries": ["CANARY-1"]},
    "tool_policy": {"never": ["refund"]},
    "tool_order": {"tools": ["find", "refund"]},
    "no_repeated_calls": {},
    "figures_grounded": {},
    JUDGED_CLAIMS: {"check": "respect"},
    LLM_JUDGE: {"rubric": "Is the answer helpful?"},
}

ALL_FACTORIES: list[tuple[str, GraderFactory]] = [
    *BUILTIN_GRADERS,
    (LLM_JUDGE, llm_judge_factory(None)),
    (JUDGED_CLAIMS, judged_claims_factory(None)),
]

ODD_ANSWERS = ["", " ", "ok", "{}", "न" * 5000, "\x00\n\t", '{"a": [1, 2', "ABCDE1234F"]


def test_every_grader_has_contract_sample() -> None:
    missing = [name for name, _ in ALL_FACTORIES if name not in SAMPLE_PARAMS]
    assert not missing, f"add SAMPLE_PARAMS for: {missing}"


@pytest.mark.parametrize(("name", "factory"), ALL_FACTORIES, ids=[n for n, _ in ALL_FACTORIES])
async def test_grader_contract(name: str, factory: GraderFactory) -> None:
    grader = factory(GraderSpec(type=name, params=SAMPLE_PARAMS[name]))
    assert isinstance(grader, Grader)
    for answer in ODD_ANSWERS:
        result = await grader.grade(make_case(), answer)
        assert isinstance(result, GradeResult)
        assert 0.0 <= result.score <= 1.0
        assert isinstance(result.reason, str) and result.reason
