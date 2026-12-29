"""Pure regression detection between a baseline and a candidate run."""

from __future__ import annotations

from collections.abc import Sequence
from math import comb

from trellis_core.domain.enums import Verdict
from trellis_core.domain.reports import (
    CaseFlip,
    ComparisonResult,
    Regression,
    RunSummary,
    Stats,
    TargetSummary,
)
from trellis_core.domain.results import CaseResult

OVERALL_SCOPE = "overall"
CATEGORY_SCOPE_PREFIX = "category:"
NO_VERDICT = frozenset({Verdict.SKIPPED, Verdict.NOT_ANSWERED})


def find_regressions(
    baseline: TargetSummary, candidate: TargetSummary, max_drop: float
) -> list[Regression]:
    """Return overall and per-category pass-rate drops larger than max_drop."""
    scopes: list[tuple[str, Stats, Stats]] = [(OVERALL_SCOPE, baseline.overall, candidate.overall)]
    for name, before in baseline.by_category.items():
        after = candidate.by_category.get(name)
        if after is not None:
            scopes.append((CATEGORY_SCOPE_PREFIX + name, before, after))
    regressions = []
    for scope, before, after in scopes:
        if before.pass_rate is None or after.pass_rate is None:
            continue
        if before.pass_rate - after.pass_rate > max_drop:
            regressions.append(
                Regression(
                    target=baseline.target,
                    scope=scope,
                    before=before.pass_rate,
                    after=after.pass_rate,
                )
            )
    return regressions


def find_flips(
    baseline: Sequence[CaseResult], candidate: Sequence[CaseResult]
) -> tuple[list[CaseFlip], list[CaseFlip]]:
    """Return (newly_failing, newly_passing) cases, using each case's first repeat."""
    before = _first_repeat_verdicts(baseline)
    after = _first_repeat_verdicts(candidate)
    failing: list[CaseFlip] = []
    passing: list[CaseFlip] = []
    for key, old in sorted(before.items()):
        new = after.get(key)
        if new is None or new == old or NO_VERDICT & {old, new}:
            continue
        flip = CaseFlip(case_id=key[1], target=key[0], before=old.value, after=new.value)
        if old is Verdict.PASSED:
            failing.append(flip)
        elif new is Verdict.PASSED:
            passing.append(flip)
    return failing, passing


def _first_repeat_verdicts(results: Sequence[CaseResult]) -> dict[tuple[str, str], Verdict]:
    return {(r.target, r.case_id): r.verdict for r in results if r.repeat == 0}


def compare_runs(
    baseline: RunSummary,
    candidate: RunSummary,
    baseline_results: Sequence[CaseResult],
    candidate_results: Sequence[CaseResult],
    max_drop: float,
) -> ComparisonResult:
    """Compare two runs target by target; targets missing from the candidate are reported."""
    regressions: list[Regression] = []
    missing: list[str] = []
    unanswered: list[str] = []
    for before in baseline.targets:
        after = candidate.for_target(before.target)
        if after is None:
            missing.append(before.target)
            continue
        if after.overall.unanswered and not before.overall.unanswered:
            unanswered.append(before.target)
        regressions.extend(find_regressions(before, after, max_drop))
    failing, passing = find_flips(baseline_results, candidate_results)
    return ComparisonResult(
        baseline_run=baseline.run_id,
        candidate_run=candidate.run_id,
        max_drop=max_drop,
        regressions=regressions,
        newly_failing=failing,
        newly_passing=passing,
        missing_targets=missing,
        unanswered_targets=unanswered,
    )


def flip_p_value(fixed: int, broken: int) -> float:
    """Exact two-sided McNemar test: how often chance alone gives flips this uneven.

    Only cases whose verdict changed say anything about which run is better.
    """
    n = fixed + broken
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(fixed, broken) + 1)) / 2**n
    return min(1.0, 2 * tail)
