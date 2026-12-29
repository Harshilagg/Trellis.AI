"""Rich rendering for the CLI. Only presentation lives here; no business logic."""

from __future__ import annotations

from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

from trellis_core.cli.common import console
from trellis_core.domain.enums import Verdict
from trellis_core.domain.reports import AgreementStats, ComparisonResult, RunSummary
from trellis_core.domain.results import CaseResult
from trellis_core.reporting._view import ci as _ci
from trellis_core.reporting._view import ms, pct, usd

SUMMARY_COLUMNS = (
    "Pass rate",
    "95% CI",
    "Pass",
    "Fail",
    "Err",
    "Skip",
    "No answer",
    "p50",
    "p95",
    "$/1k req",
    "Consistency",
)


class RichProgress:
    """ProgressListener that draws a progress bar with a live failure count."""

    def __init__(self) -> None:
        self._progress = Progress(
            TextColumn("[bold]Running"),
            BarColumn(),
            MofNCompleteColumn(),
            TextColumn("[red]{task.fields[failed]} failed"),
            TimeElapsedColumn(),
            console=console,
            transient=False,
        )
        self._task = self._progress.add_task("run", total=0, failed=0)
        self._failed = 0
        self._started = False

    def __enter__(self) -> RichProgress:
        return self

    def __exit__(self, *_: object) -> None:
        if self._started:
            self._progress.stop()

    def on_start(self, total: int, already_done: int) -> None:
        """Show the bar once work is known; resumed work starts partially filled."""
        self._progress.update(self._task, total=total, completed=already_done)
        self._progress.start()
        self._started = True

    def on_result(self, result: CaseResult) -> None:
        """Advance the bar and count failures/errors."""
        if result.verdict in (Verdict.FAILED, Verdict.ERROR):
            self._failed += 1
        self._progress.update(self._task, advance=1, failed=self._failed)


def summary_table(summary: RunSummary) -> Table:
    """One row per target with headline metrics."""
    table = Table(title=f"{summary.pack_name} · {summary.run_id}")
    table.add_column("Target", overflow="fold")
    for column in SUMMARY_COLUMNS:
        table.add_column(column, justify="right", overflow="fold")
    for t in summary.targets:
        o = t.overall
        table.add_row(
            t.target,
            "no result" if o.unanswered else pct(o.pass_rate),
            pct(None) if o.unanswered else _ci(o),
            str(o.passed),
            str(o.failed),
            str(o.errors),
            str(o.skipped),
            str(o.not_answered),
            ms(t.latency_p50_ms),
            ms(t.latency_p95_ms),
            usd(t.cost_per_1k_requests_usd),
            pct(t.consistency),
        )
    return table


def comparison_table(result: ComparisonResult) -> Table:
    """Regressions found when comparing two runs."""
    table = Table(title=f"Regressions (max drop {result.max_drop:.1%})")
    for column in ("Target", "Scope", "Before", "After", "Drop"):
        table.add_column(column)
    for r in result.regressions:
        table.add_row(r.target, r.scope, pct(r.before), pct(r.after), f"[red]{r.drop:.1%}")
    return table


def agreement_table(stats: AgreementStats) -> Table:
    """Judge vs human agreement summary and confusion counts."""
    table = Table(title="Judge vs human labels")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    kappa = "—" if stats.cohens_kappa is None else f"{stats.cohens_kappa:.3f}"
    rows = [
        ("Labelled answers matched", str(stats.n)),
        ("Agreement", pct(stats.agreement)),
        ("Cohen's kappa", kappa),
        ("Judge pass / human pass", str(stats.true_positive)),
        ("Judge fail / human fail", str(stats.true_negative)),
        ("Judge pass / human FAIL", str(stats.false_positive)),
        ("Judge fail / human PASS", str(stats.false_negative)),
        ("Labels without a judge verdict", str(stats.unmatched_labels)),
    ]
    for metric, value in rows:
        table.add_row(metric, value)
    return table
