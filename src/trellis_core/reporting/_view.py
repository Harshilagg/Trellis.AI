"""Presentation helpers shared by the Markdown and HTML reporters (formatting, grouping)."""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from trellis_core.domain.enums import Verdict
from trellis_core.domain.reports import RunReport, Stats, TargetSummary
from trellis_core.domain.results import CaseResult, GraderOutcome
from trellis_core.stats.categories import Check, fold_never_ran
from trellis_core.stats.scoring import BREAKDOWN_KEYS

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


def ci(stats: Stats | None) -> str:
    """'80.1–92.0%' 95% Wilson interval, or '—'."""
    interval = stats.ci95 if stats is not None else None
    if interval is None:
        return MISSING
    low, high = interval
    return f"{low:.1%}–{high:.1%}"


def pct_ci(stats: Stats | None) -> str:
    """'87.3% (95% CI 80.1–92.0%)'."""
    if stats is None or stats.pass_rate is None:
        return MISSING
    return f"{stats.pass_rate:.1%} (95% CI {ci(stats)})"


def split_unanswered(report: RunReport) -> tuple[RunReport, list[tuple[str, str]]]:
    """Take out targets that never answered: 0% would read as a score, not an outage.

    Returns the report without them, and (target, what happened) for each.
    """
    out = [t for t in report.summary.targets if t.overall.unanswered]
    names = {t.target for t in out}
    skipped = report.manifest.skipped_models
    notes = [
        (
            t.target,
            skipped.get(t.target)
            or (f"all {t.overall.total} requests failed" if t.overall.total else "not run yet"),
        )
        for t in out
    ]
    kept = [t for t in report.summary.targets if t.target not in names]
    summary = report.summary.model_copy(update={"targets": kept})
    results = [r for r in report.results if r.target not in names]
    return report.model_copy(update={"summary": summary, "results": results}), notes


def stopped_early(report: RunReport) -> list[tuple[str, str]]:
    """(target, why) for targets that answered some cases before being skipped."""
    skipped = report.manifest.skipped_models
    return [(t.target, skipped[t.target]) for t in report.summary.targets if t.target in skipped]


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
    expected: str = ""
    quotes: tuple[str, ...] = ()


def expected_answer(metadata: Mapping[str, Any]) -> str:
    """The case's reference answer, if the pack carries one."""
    return str(metadata.get("expected_answer") or "")


def source_quotes(metadata: Mapping[str, Any]) -> tuple[str, ...]:
    """Source quote(s) from metadata.source.quote / .quotes."""
    source = metadata.get("source")
    if not isinstance(source, Mapping):
        return ()
    quotes = source.get("quotes") or ([source["quote"]] if source.get("quote") else [])
    return tuple(str(q) for q in quotes)


@dataclass(frozen=True)
class Breakdown:
    """One metadata key (e.g. topic): values x targets."""

    key: str
    values: list[str]
    stats: dict[tuple[str, str], Stats]  # (value, target) -> stats


def breakdowns(report: RunReport) -> list[Breakdown]:
    """Every metadata breakdown present in any target, in BREAKDOWN_KEYS order."""
    out: list[Breakdown] = []
    for key in BREAKDOWN_KEYS:
        values: set[str] = set()
        cells: dict[tuple[str, str], Stats] = {}
        for target in report.summary.targets:
            for value, stats in target.by_metadata.get(key, {}).items():
                values.add(value)
                cells[(value, target.target)] = stats
        if values:
            out.append(Breakdown(key, sorted(values), cells))
    return out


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
            failed=_failed(r) or [("target", r.error or "")],
            expected=expected_answer(report.case_metadata.get(r.case_id, {})),
            quotes=source_quotes(report.case_metadata.get(r.case_id, {})),
        )
        for r in report.results
        if r.verdict in (Verdict.FAILED, Verdict.ERROR)
    ]
    rows.sort(key=lambda f: (f.target, f.case_id, f.repeat))
    return rows[:MAX_FAILURES_SHOWN]


def _failed(result: CaseResult) -> list[tuple[str, str]]:
    """(grader, reason) of each failed check, with one line for a tool that never ran."""
    lines = [Check(g.grader, None, False, g.result.reason) for g in result.failed_grades()]
    return [(c.grader, c.reason) for c in fold_never_ran(lines)]


def not_answered(report: RunReport) -> list[CaseResult]:
    """Results without an answer because the target was unavailable; they are not in any rate."""
    return [r for r in report.results if r.verdict is Verdict.NOT_ANSWERED]


def optional_missed(report: RunReport) -> list[tuple[CaseResult, str]]:
    """(result, reason) for each optional check that was missed. It never fails a case."""
    return [(r, reason) for r in report.results for g in r.grades for reason in _missed_reasons(g)]


def _missed_reasons(grade: GraderOutcome) -> list[str]:
    if grade.check:
        return []  # ready-made checks have a table of their own
    points = grade.result.points
    if points is not None:
        return [p.reason or p.point for p in points if not p.required and p.passed is False]
    return [grade.result.reason] if grade.optional and grade.result.passed is False else []


CHART_WIDTH = 720
ROW_HEIGHT = 34
LABEL_WIDTH = 170
VALUE_WIDTH = 150
TOP = 28


def ci_chart_svg(targets: Sequence[TargetSummary]) -> str:
    """Pass rate per target as a dot with its 95% CI, on a fixed 0-100% axis (inline SVG).

    One series, one hue, so no legend; each row is direct-labelled and has a hover tooltip.
    """
    rows = [t for t in targets if t.overall.pass_rate is not None]
    if not rows:
        return ""
    plot_w = CHART_WIDTH - LABEL_WIDTH - VALUE_WIDTH
    height = TOP + ROW_HEIGHT * len(rows) + 8

    def x(rate: float) -> float:
        return LABEL_WIDTH + rate * plot_w

    parts = [
        f'<svg class="ci-chart" viewBox="0 0 {CHART_WIDTH} {height}" role="img" '
        f'aria-label="Pass rate by target with 95% confidence intervals">'
    ]
    for tick in (0, 0.25, 0.5, 0.75, 1.0):
        tx = x(tick)
        parts.append(
            f'<line class="grid" x1="{tx:.1f}" x2="{tx:.1f}" y1="{TOP - 6}" y2="{height - 8}"/>'
            f'<text class="tick" x="{tx:.1f}" y="{TOP - 12}" text-anchor="middle">'
            f"{tick:.0%}</text>"
        )
    for i, t in enumerate(sorted(rows, key=lambda r: -(r.overall.pass_rate or 0))):
        stats = t.overall
        rate = stats.pass_rate or 0.0
        low, high = stats.ci95 or (rate, rate)
        cy = TOP + ROW_HEIGHT * i + ROW_HEIGHT / 2
        name = html.escape(t.target)
        tip = html.escape(
            f"{t.target}: {rate:.1%} pass ({counts(stats)}), 95% CI {low:.1%}–{high:.1%}"
        )
        parts.append(
            f'<g class="row"><title>{tip}</title>'
            f'<rect class="hit" x="0" y="{cy - ROW_HEIGHT / 2:.1f}" width="{CHART_WIDTH}" '
            f'height="{ROW_HEIGHT}"/>'
            f'<text class="name" x="{LABEL_WIDTH - 12}" y="{cy + 4:.1f}" text-anchor="end">'
            f"{name}</text>"
            f'<line class="ci" x1="{x(low):.1f}" x2="{x(high):.1f}" y1="{cy:.1f}" y2="{cy:.1f}"/>'
            f'<line class="cap" x1="{x(low):.1f}" x2="{x(low):.1f}" y1="{cy - 6:.1f}" '
            f'y2="{cy + 6:.1f}"/>'
            f'<line class="cap" x1="{x(high):.1f}" x2="{x(high):.1f}" y1="{cy - 6:.1f}" '
            f'y2="{cy + 6:.1f}"/>'
            f'<circle class="dot" cx="{x(rate):.1f}" cy="{cy:.1f}" r="5"/>'
            f'<text class="value" x="{LABEL_WIDTH + plot_w + 12}" y="{cy + 4:.1f}">'
            f'{rate:.1%} <tspan class="muted">[{low:.0%}–{high:.0%}]</tspan></text></g>'
        )
    parts.append("</svg>")
    return "".join(parts)
