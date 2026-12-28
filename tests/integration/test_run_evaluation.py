from pathlib import Path

import pytest

from trellis_core.domain.enums import Verdict
from trellis_core.domain.errors import ConfigError, PackValidationError
from trellis_core.engine.run_evaluation import RunRequest
from trellis_core.storage.jsonl_result_store import RESULTS_FILE
from trellis_evals.container import Container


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
    from trellis_core.config.settings import AppConfig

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


async def test_daily_cap_stops_the_run_cleanly_and_resume_finishes(
    container: Container, pack_path: Path
) -> None:
    from trellis_core.domain.errors import DailyCapReached, RunAbort

    run = container.run_evaluation(concurrency=1)
    mock = container.target("mock")
    inner = mock._inner  # type: ignore[attr-defined]
    original = inner.send
    calls = {"n": 0}

    async def capped(request):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] > 2:
            raise DailyCapReached("mock")
        return await original(request)

    inner.send = capped
    with pytest.raises(RunAbort) as stopped:
        await run.execute(RunRequest(pack_ref=str(pack_path), target_names=("mock",), run_id="cap"))
    assert stopped.value.run_id == "cap"
    stored = container.result_store().load_results("cap")
    assert len(stored) == 2 and all(r.error is None for r in stored)  # nothing recorded as error

    plan = run.plan(RunRequest(run_id="cap", resume=True))
    assert plan["mock"][0] == 3

    inner.send = original
    outcome = await run.execute(RunRequest(run_id="cap", resume=True))
    assert len(outcome.results) == 5


def test_models_file_targets_are_only_ranked_models() -> None:
    from trellis_core.config.settings import AppConfig, apply_models_file
    from trellis_core.guard.llm_models import ModelsFile

    models = ModelsFile.model_validate(
        {
            "providers": {
                "p": {
                    "base_url": "https://p.test/v1",
                    "api_key_env": "K",
                    "free_check": "listed",
                    "daily_cap_per_model": 5,
                }
            },
            "models": [
                {"name": "a", "maker": "A", "provider": "p", "model": "a", "roles": ["ranked"]},
                {
                    "name": "x",
                    "maker": "X",
                    "provider": "p",
                    "model": "x",
                    "roles": ["cross_check_judge"],
                },
                {"name": "j", "maker": "J", "provider": "p", "model": "j", "roles": ["judge"]},
            ],
        }
    )
    config = apply_models_file(AppConfig(), models)
    assert set(config.targets) == {"a"}  # not x, and no implicit mock
    assert config.judge is not None and config.judge.model == "j"
