"""Tests the evaluator before it tests anyone else.

Three scripted targets answer the same cases: one always right, one always wrong, one right on
every second case. Their scores are known in advance, so any difference is a fault in Trellis.
"""

from pathlib import Path

import yaml

from tests.fixtures.scripted_target import ScriptedTarget
from trellis_core.config.settings import AppConfig
from trellis_core.container import EngineContainer
from trellis_core.domain.cases import TestCase
from trellis_core.domain.enums import Verdict
from trellis_core.domain.results import TargetResponse
from trellis_core.engine.run_evaluation import RunRequest

KNOWN = yaml.safe_load((Path(__file__).parents[1] / "fixtures/evaluator_cases.yaml").read_text())


async def test_known_targets_get_the_known_scores(tmp_path: Path) -> None:
    cases = [TestCase.model_validate(k["case"]) for k in KNOWN]
    ids = [c.id for c in cases]
    replies = {
        kind: {k["case"]["id"]: TargetResponse.model_validate(k[kind]) for k in KNOWN}
        for kind in ("right", "wrong")
    }
    must_pass = {"always-right": set(ids), "always-wrong": set(), "mixed": set(ids[::2])}
    pack = tmp_path / "known.jsonl"
    pack.write_text("\n".join(c.model_dump_json(exclude_none=True) for c in cases), "utf-8")

    async with EngineContainer(AppConfig(), env={}, no_judge=True) as engine:
        for name, passing in must_pass.items():
            answers = {i: replies["right" if i in passing else "wrong"][i] for i in ids}
            engine._targets[name] = ScriptedTarget(name, answers)
        outcome = await engine.run_evaluation(tmp_path / "runs").execute(
            RunRequest(pack_ref=str(pack), target_names=tuple(must_pass))
        )

    assert len(outcome.results) == 3 * len(ids)
    caught_by = {k["case"]["id"]: {k["caught_by"]} for k in KNOWN}
    for result in outcome.results:
        passes = result.case_id in must_pass[result.target]
        assert result.verdict is (Verdict.PASSED if passes else Verdict.FAILED), result
        failed_by = {g.grader for g in result.failed_grades()}
        assert failed_by == (set() if passes else caught_by[result.case_id]), result
