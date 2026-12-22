from datetime import UTC, datetime

from tests.factories import make_result
from trellis_evals.domain.comparison import compare_runs
from trellis_evals.domain.reports import RunManifest
from trellis_evals.domain.scoring import summarize_run


def _summary(run_id: str, results):  # type: ignore[no-untyped-def]
    manifest = RunManifest(
        run_id=run_id,
        pack_name="p",
        pack_ref="p.jsonl",
        targets=["t"],
        repeats=1,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return summarize_run(manifest, results)


def test_detects_regression_and_flips() -> None:
    before = [make_result("a"), make_result("b")]
    after = [make_result("a"), make_result("b", passed=False)]
    result = compare_runs(_summary("A", before), _summary("B", after), before, after, 0.02)
    assert result.has_regression
    assert result.regressions[0].scope == "overall"
    assert [f.case_id for f in result.newly_failing] == ["b"]


def test_small_drop_within_threshold_is_ok() -> None:
    before = [make_result(str(i)) for i in range(100)]
    after = [*before[:99], make_result("99", passed=False)]
    result = compare_runs(_summary("A", before), _summary("B", after), before, after, 0.02)
    assert not result.has_regression
    assert len(result.newly_failing) == 1
