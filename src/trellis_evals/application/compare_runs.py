"""CompareRuns use case: detect pass-rate regressions between a baseline and a candidate."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_evals.domain.comparison import compare_runs
from trellis_evals.domain.ports import ResultStore
from trellis_evals.domain.reports import ComparisonResult
from trellis_evals.domain.scoring import latest_per_key, summarize_run


@dataclass(frozen=True)
class RunLocation:
    """Where a stored run lives: a store plus the run id inside it."""

    store: ResultStore
    run_id: str


class CompareRuns:
    """Loads two runs, recomputes their summaries and diffs them (pure logic in domain)."""

    def execute(
        self, baseline: RunLocation, candidate: RunLocation, max_drop: float
    ) -> ComparisonResult:
        """Return regressions beyond max_drop plus per-case verdict flips."""
        before = latest_per_key(baseline.store.load_results(baseline.run_id))
        after = latest_per_key(candidate.store.load_results(candidate.run_id))
        return compare_runs(
            summarize_run(baseline.store.load_manifest(baseline.run_id), before),
            summarize_run(candidate.store.load_manifest(candidate.run_id), after),
            before,
            after,
            max_drop,
        )
