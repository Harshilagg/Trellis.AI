"""Pure regression detection between a baseline and a candidate run."""

from __future__ import annotations

from collections.abc import Sequence

from trellis_evals.domain.enums import Verdict
from trellis_evals.domain.models import CaseResult
from trellis_evals.domain.reports import (
    CaseFlip,
    ComparisonResult,
    Regression,
    RunSummary,
    Stats,
    TargetSummary,
)

OVERALL_SCOPE = "overall"
CATEGORY_SCOPE_PREFIX = "category:"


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
        if new is None or new == old or Verdict.SKIPPED in (old, new):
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
    for before in baseline.targets:
        after = candidate.for_target(before.target)
        if after is None:
            missing.append(before.target)
            continue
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
    )
