"""Pure aggregation: turn CaseResults into pass rates, latency, cost and consistency."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from trellis_core.domain.enums import Verdict
from trellis_core.domain.reports import RunManifest, RunSummary, Stats, TargetSummary
from trellis_core.domain.results import CaseKey, CaseResult, GradeResult


def tally(results: Iterable[CaseResult]) -> Stats:
    """Count verdicts for a group of case results."""
    counts = {verdict: 0 for verdict in Verdict}
    for result in results:
        counts[result.verdict] += 1
    return Stats(
        total=sum(counts.values()),
        passed=counts[Verdict.PASSED],
        failed=counts[Verdict.FAILED],
        skipped=counts[Verdict.SKIPPED],
        errors=counts[Verdict.ERROR],
        not_answered=counts[Verdict.NOT_ANSWERED],
    )


def tally_grades(grades: Iterable[GradeResult]) -> Stats:
    """Count pass/fail/skip for individual grader results."""
    passed = failed = skipped = 0
    for grade in grades:
        if grade.passed is None:
            skipped += 1
        elif grade.passed:
            passed += 1
        else:
            failed += 1
    return Stats(total=passed + failed + skipped, passed=passed, failed=failed, skipped=skipped)


def percentile(values: Sequence[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0-100); None for an empty sequence."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def consistency(results: Iterable[CaseResult]) -> float | None:
    """Mean share of repeats agreeing with each case's majority verdict.

    Only cases with at least two decided repeats count; None if there are none.
    """
    verdicts_by_case: dict[str, list[bool]] = defaultdict(list)
    for result in results:
        if result.verdict not in (Verdict.SKIPPED, Verdict.NOT_ANSWERED):
            verdicts_by_case[result.case_id].append(result.verdict is Verdict.PASSED)
    shares = [_majority_share(v) for v in verdicts_by_case.values() if len(v) >= 2]
    return sum(shares) / len(shares) if shares else None


def _majority_share(verdicts: list[bool]) -> float:
    passes = sum(verdicts)
    return max(passes, len(verdicts) - passes) / len(verdicts)


BREAKDOWN_KEYS = ("topic", "subsector", "task", "language", "behaviour", "difficulty")
CaseMetadata = Mapping[str, Mapping[str, Any]]


def metadata_breakdown(
    results: Sequence[CaseResult], metadata: CaseMetadata, keys: Sequence[str] = BREAKDOWN_KEYS
) -> dict[str, dict[str, Stats]]:
    """Stats per value of each metadata key (keys no case carries are left out)."""
    out: dict[str, dict[str, Stats]] = {}
    for key in keys:
        groups: dict[str, list[CaseResult]] = defaultdict(list)
        for result in results:
            value = metadata.get(result.case_id, {}).get(key)
            if value not in (None, ""):
                groups[str(value)].append(result)
        if groups:
            out[key] = {name: tally(group) for name, group in sorted(groups.items())}
    return out


def summarize_target(
    target: str, results: Sequence[CaseResult], metadata: CaseMetadata | None = None
) -> TargetSummary:
    """Aggregate every metric for one target's results."""
    latencies = [r.latency_ms for r in results if r.error is None]
    costs = [r.cost_usd for r in results if r.cost_usd is not None]
    total_cost = sum(costs) if costs else None
    cost_per_1k = total_cost / len(costs) * 1000 if total_cost is not None else None
    return TargetSummary(
        target=target,
        overall=tally(results),
        by_category=_group_stats(results),
        by_grader=_grader_stats(results),
        by_metadata=metadata_breakdown(results, metadata) if metadata else {},
        latency_p50_ms=percentile(latencies, 50),
        latency_p95_ms=percentile(latencies, 95),
        total_cost_usd=total_cost,
        cost_per_1k_requests_usd=cost_per_1k,
        input_tokens=sum(r.usage.input_tokens for r in results),
        output_tokens=sum(r.usage.output_tokens for r in results),
        consistency=consistency(results),
    )


def _group_stats(results: Sequence[CaseResult]) -> dict[str, Stats]:
    groups: dict[str, list[CaseResult]] = defaultdict(list)
    for result in results:
        groups[result.category.value].append(result)
    return {name: tally(group) for name, group in sorted(groups.items())}


def _grader_stats(results: Sequence[CaseResult]) -> dict[str, Stats]:
    groups: dict[str, list[GradeResult]] = defaultdict(list)
    for result in results:
        for outcome in result.grades:
            groups[outcome.grader].append(outcome.result)
    return {name: tally_grades(group) for name, group in sorted(groups.items())}


def summarize_run(
    manifest: RunManifest, results: Sequence[CaseResult], metadata: CaseMetadata | None = None
) -> RunSummary:
    """Build the run summary, one TargetSummary per target in manifest order."""
    by_target: dict[str, list[CaseResult]] = defaultdict(list)
    for result in results:
        by_target[result.target].append(result)
    return RunSummary(
        run_id=manifest.run_id,
        pack_name=manifest.pack_name,
        created_at=manifest.created_at,
        repeats=manifest.repeats,
        targets=[summarize_target(name, by_target[name], metadata) for name in manifest.targets],
    )


def latest_per_key(results: Iterable[CaseResult]) -> list[CaseResult]:
    """Keep the last result for each (case, target, repeat): resumed runs re-try errors."""
    latest: dict[CaseKey, CaseResult] = {}
    for result in results:
        latest[result.key] = result
    return list(latest.values())
