"""Presentation helpers shared by the Markdown and HTML reporters (formatting, grouping)."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_evals.domain.enums import Verdict
from trellis_evals.domain.reports import RunReport, Stats, TargetSummary

MAX_FAILURES_SHOWN = 200
MISSING = "—"


def pct(value: float | None) -> str:
    """0.873 -> '87.3%'."""
    return MISSING if value is None else f"{value:.1%}"


def ms(value: float | None) -> str:
    """Milliseconds with no decimals."""
    return MISSING if value is None else f"{value:,.0f} ms"


def usd(value: float | None) -> str:
    """Dollar amount with enough precision for small per-request costs."""
    return MISSING if value is None else f"${value:,.4f}"


def counts(stats: Stats) -> str:
    """'12/20' style passed/decided count."""
    return f"{stats.passed}/{stats.decided}"


@dataclass(frozen=True)
class FailureView:
    """One failed or errored case, flattened for display."""

    case_id: str
    category: str
    target: str
    repeat: int
    verdict: str
    input: str
    context: list[str]
    answer: str
    failed: list[tuple[str, str]]  # (grader, reason)


def categories(report: RunReport) -> list[str]:
    """Every category seen in any target, sorted."""
    names: set[str] = set()
    for target in report.summary.targets:
        names.update(target.by_category)
    return sorted(names)


def category_stats(target: TargetSummary, category: str) -> Stats | None:
    """Stats for one cell of the category x target table."""
    return target.by_category.get(category)


def failures(report: RunReport) -> list[FailureView]:
    """Failed/errored results, ordered by target then case id, capped for readability."""
    rows = [
        FailureView(
            case_id=r.case_id,
            category=r.category.value,
            target=r.target,
            repeat=r.repeat,
            verdict=r.verdict.value,
            input=report.case_inputs.get(r.case_id, ""),
            context=report.case_contexts.get(r.case_id, []),
            answer=r.answer if r.answer is not None else "",
            failed=[(g.grader, g.result.reason) for g in r.failed_grades()]
            or [("target", r.error or "")],
        )
        for r in report.results
        if r.verdict in (Verdict.FAILED, Verdict.ERROR)
    ]
    rows.sort(key=lambda f: (f.target, f.case_id, f.repeat))
    return rows[:MAX_FAILURES_SHOWN]
