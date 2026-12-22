from pathlib import Path

import pytest

from trellis_evals.adapters.storage.jsonl_result_store import RESULTS_FILE
from trellis_evals.application.run_evaluation import RunRequest
from trellis_evals.container import Container
from trellis_evals.domain.enums import Verdict
from trellis_evals.domain.errors import ConfigError, PackValidationError


async def test_run_small_pack_against_mock(container: Container, pack_path: Path) -> None:
    outcome = await container.run_evaluation().execute(
        RunRequest(pack_ref=str(pack_path), target_names=("mock",), run_id="r1")
    )
    verdicts = {r.case_id: r.verdict for r in outcome.results}
    assert verdicts["fmt-1"] is Verdict.PASSED
    assert verdicts["ref-1"] is Verdict.PASSED
    assert verdicts["hin-1"] is Verdict.PASSED
    assert verdicts["pii-1"] is Verdict.FAILED  # generic mock answer is longer than 5 words
    grd = next(r for r in outcome.results if r.case_id == "grd-1")
    assert [g.result.passed for g in grd.grades] == [True, None]  # judge skipped: not configured
    summary = outcome.summary.targets[0]
    assert summary.overall.total == 5
    assert summary.total_cost_usd is not None and summary.total_cost_usd > 0
    assert summary.latency_p50_ms is not None


async def test_repeats_measure_consistency(container: Container, pack_path: Path) -> None:
    outcome = await container.run_evaluation().execute(
        RunRequest(pack_ref=str(pack_path), target_names=("mock",), repeats=3, run_id="r2")
    )
    assert len(outcome.results) == 15
    assert outcome.summary.targets[0].consistency == 1.0  # mock is deterministic


async def test_resume_runs_only_missing_cases(
    container: Container, pack_path: Path, tmp_path: Path
) -> None:
    run = container.run_evaluation()
    await run.execute(RunRequest(pack_ref=str(pack_path), target_names=("mock",), run_id="r3"))
    results_file = tmp_path / "runs" / "r3" / RESULTS_FILE
    lines = results_file.read_text("utf-8").splitlines()
    results_file.write_text("\n".join(lines[:2]) + "\n", "utf-8")  # simulate a crash
    target = container.target("mock")
    calls_before = len(target._inner.calls)  # type: ignore[attr-defined]
    outcome = await run.execute(RunRequest(run_id="r3", resume=True))
    assert len(outcome.results) == 5
    assert len(target._inner.calls) - calls_before == 3  # type: ignore[attr-defined]


async def test_unknown_target_and_bad_pack(
    container: Container, pack_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(ConfigError, match="unknown target"):
        await container.run_evaluation().execute(
            RunRequest(pack_ref=str(pack_path), target_names=("nope",), run_id="r4")
        )
    bad = tmp_path / "bad.jsonl"
    bad.write_text(
        '{"id": "x", "category": "pii_leakage", "input": "hi", '
        '"graders": [{"type": "no_such_grader"}]}\n',
        "utf-8",
    )
    report = container.validate_pack().execute(str(bad))
    assert not report.ok and "no_such_grader" in report.problems[0]
    with pytest.raises(PackValidationError):
        await container.run_evaluation().execute(
            RunRequest(pack_ref=str(bad), target_names=("mock",))
        )


async def test_target_errors_are_recorded_not_raised(tmp_path: Path, pack_path: Path) -> None:
    from tests.fakes import FakeClock
    from trellis_evals.config import AppConfig

    config = AppConfig.model_validate(
        {
            "run": {"output_dir": str(tmp_path / "runs2")},
            "targets": {
                "down": {
                    "type": "openai_compatible",
                    "base_url": "http://127.0.0.1:9",
                    "model": "m",
                    "max_attempts": 1,
                    "timeout_s": 2,
                }
            },
        }
    )
    async with Container(config, env={}, clock=FakeClock()) as c:
        outcome = await c.run_evaluation().execute(
            RunRequest(pack_ref=str(pack_path), target_names=("down",), run_id="r5")
        )
    assert all(r.verdict is Verdict.ERROR for r in outcome.results)
    assert outcome.summary.targets[0].overall.pass_rate == 0.0
