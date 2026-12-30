"""The invented answers for the real grader test, and what that test would ask. Sends nothing."""

import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from trellis_core.domain.claims import ClaimCheck
from trellis_core.domain.results import GraderSpec, TargetRequest, TargetResponse
from trellis_core.graders.claims import judged_claims_factory
from trellis_core.judges.claims_judge import OpenAIClaimsJudge

TOOL = runpy.run_path(str(Path(__file__).parents[2] / "tools" / "grader_test.py"))
ANSWERS: list[dict[str, Any]] = TOOL["answers"]()


def test_ten_for_each_check_half_of_them_wrong() -> None:
    for check in ClaimCheck:
        good = [a["good"] for a in ANSWERS if a["check"] == check]
        assert (len(good), sum(good)) == (10, 5), check


@pytest.mark.parametrize("mode", TOOL["MODES"])
@pytest.mark.parametrize("answer", ANSWERS, ids=[a["id"] for a in ANSWERS])
async def test_every_answer_reaches_the_grader(answer: dict[str, Any], mode: str) -> None:
    asked: list[Any] = []

    class Empty:
        name = "empty"

        async def send(self, request: TargetRequest) -> TargetResponse:
            asked.append(json.loads(request.messages[1].content))
            checks = [{"check": c, "claims": []} for c in asked[0]["checks"]]
            return TargetResponse(text=json.dumps({"checks": checks}))

    spec = GraderSpec(type="judged_claims", params=TOOL["asked"](answer, mode))
    result = await TOOL["ask"](judged_claims_factory(OpenAIClaimsJudge(Empty()))(spec), answer)
    assert result.reason == "the AI grader found nothing to check"  # so nothing kept it from asking
    [sent] = asked
    assert answer["check"] in sent["checks"]
    assert mode == "together" or len(sent["checks"]) == 1
