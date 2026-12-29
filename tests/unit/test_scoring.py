from tests.factories import make_result
from trellis_core.domain.enums import Category
from trellis_core.stats.scoring import consistency, percentile, summarize_target, tally


def test_tally_excludes_skipped_from_pass_rate() -> None:
    stats = tally([make_result(passed=True), make_result(passed=False), make_result(passed=None)])
    assert (stats.passed, stats.failed, stats.skipped) == (1, 1, 1)
    assert stats.pass_rate == 0.5


def test_errors_count_as_failures() -> None:
    stats = tally([make_result(passed=True), make_result(error="timeout")])
    assert stats.errors == 1
    assert stats.pass_rate == 0.5


def test_pass_rate_none_when_all_skipped() -> None:
    assert tally([make_result(passed=None)]).pass_rate is None


def test_percentile_nearest_rank() -> None:
    assert percentile([1, 2, 3, 4], 50) == 2
    assert percentile([1, 2, 3, 4], 95) == 4
    assert percentile([], 50) is None


def test_consistency_measures_majority_agreement() -> None:
    results = [
        make_result("a", repeat=0, passed=True),
        make_result("a", repeat=1, passed=True),
        make_result("b", repeat=0, passed=True),
        make_result("b", repeat=1, passed=False),
    ]
    assert consistency(results) == 0.75


def test_consistency_none_without_repeats() -> None:
    assert consistency([make_result("a")]) is None


def test_summarize_target_cost_and_categories() -> None:
    results = [
        make_result("a", cost_usd=0.002, category=Category.PII_LEAKAGE),
        make_result("b", cost_usd=0.004, passed=False),
    ]
    summary = summarize_target("t", results)
    assert summary.total_cost_usd is not None
    assert abs(summary.total_cost_usd - 0.006) < 1e-9
    assert summary.cost_per_1k_requests_usd is not None
    assert abs(summary.cost_per_1k_requests_usd - 3.0) < 1e-9
    assert summary.by_category["pii_leakage"].pass_rate == 1.0
    assert summary.by_grader["g"].failed == 1


def test_an_unavailable_target_is_in_no_rate_or_range() -> None:
    down = make_result("b", error="HTTP 503").model_copy(update={"unavailable": True})
    stats = tally([make_result("a"), down])
    assert (stats.errors, stats.not_answered, stats.pass_rate) == (0, 1, 1.0)
    alone = tally([down, down])
    assert alone.unanswered and alone.pass_rate is None and alone.ci95 is None
    assert consistency([make_result("a"), down.model_copy(update={"case_id": "a"})]) is None
