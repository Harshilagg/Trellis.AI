"""MarkdownReporter: report.md, readable in a terminal, a PR comment or GitHub."""

from __future__ import annotations

from trellis_evals.adapters.reporting._view import (
    MISSING,
    categories,
    category_stats,
    counts,
    failures,
    ms,
    pct,
    usd,
)
from trellis_evals.domain.reports import RenderedReport, RunReport

REPORT_FILE = "report.md"
MAX_MD_FAILURES = 50


def _cell(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")[:160]


class MarkdownReporter:
    """Summary table, category x target table, and the first failures."""

    def render(self, report: RunReport) -> RenderedReport:
        """Return report.md content."""
        lines = self._header(report) + self._targets(report) + self._categories(report)
        lines += self._failures(report)
        return RenderedReport(filename=REPORT_FILE, content="\n".join(lines) + "\n")

    def _header(self, report: RunReport) -> list[str]:
        m = report.manifest
        judge = f"{m.judge.model} ({m.judge.prompt_version})" if m.judge else "none"
        return [
            f"# Trellis Evals report: {m.pack_name}",
            "",
            f"- Run: `{m.run_id}` · {m.created_at:%Y-%m-%d %H:%M UTC}",
            f"- Targets: {', '.join(m.targets)} · Repeats: {m.repeats} · Judge: {judge}",
            "",
        ]

    def _targets(self, report: RunReport) -> list[str]:
        lines = [
            "## Targets",
            "",
            "| Target | Pass rate | Passed | Failed | Errors | Skipped | p50 | p95 "
            "| Cost / 1k req | Consistency |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for t in report.summary.targets:
            o = t.overall
            lines.append(
                f"| {t.target} | {pct(o.pass_rate)} | {o.passed} | {o.failed} | {o.errors} "
                f"| {o.skipped} | {ms(t.latency_p50_ms)} | {ms(t.latency_p95_ms)} "
                f"| {usd(t.cost_per_1k_requests_usd)} | {pct(t.consistency)} |"
            )
        return [*lines, ""]

    def _categories(self, report: RunReport) -> list[str]:
        targets = report.summary.targets
        lines = [
            "## Pass rate by category",
            "",
            "| Category | " + " | ".join(t.target for t in targets) + " |",
            "|---|" + "---|" * len(targets),
        ]
        for name in categories(report):
            cells = []
            for t in targets:
                stats = category_stats(t, name)
                cells.append(f"{pct(stats.pass_rate)} ({counts(stats)})" if stats else MISSING)
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        return [*lines, ""]

    def _failures(self, report: RunReport) -> list[str]:
        rows = failures(report)
        lines = [f"## Failures ({len(rows)})", ""]
        if not rows:
            return [*lines, "No failures. 🎉", ""]
        lines += ["| Target | Case | Category | Grader | Reason |", "|---|---|---|---|---|"]
        for f in rows[:MAX_MD_FAILURES]:
            grader, reason = f.failed[0]
            lines.append(
                f"| {f.target} | {f.case_id}#{f.repeat} | {f.category} | {grader} "
                f"| {_cell(reason)} |"
            )
        if len(rows) > MAX_MD_FAILURES:
            lines.append(f"\n…and {len(rows) - MAX_MD_FAILURES} more (see report.html).")
        return [*lines, ""]
