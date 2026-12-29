from datetime import UTC, datetime

from tests.factories import make_result
from trellis_core.domain.reports import RunManifest
from trellis_core.stats.comparison import compare_runs
from trellis_core.stats.scoring import summarize_run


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


def test_an_outage_is_not_a_regression_but_is_reported() -> None:
    before = [make_result("a"), make_result("b")]
    down = make_result("b", error="HTTP 503").model_copy(update={"unavailable": True})
    partly = [make_result("a"), down]
    result = compare_runs(_summary("A", before), _summary("B", partly), before, partly, 0.02)
    assert not result.has_regression and not result.newly_failing and not result.unanswered_targets
    result = compare_runs(_summary("A", before), _summary("B", [down]), before, [down], 0.02)
    assert not result.has_regression and result.unanswered_targets == ["t"]
