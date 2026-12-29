"""MarkdownReporter: report.md, readable in a terminal, a PR comment or GitHub."""

from __future__ import annotations

from trellis_core.domain.reports import RenderedReport, RunReport, Stats
from trellis_core.reporting._view import (
    MISSING,
    breakdowns,
    categories,
    category_stats,
    ci,
    counts,
    failures,
    ms,
    pct,
    split_unanswered,
    stopped_early,
    usd,
)

REPORT_FILE = "report.md"
MAX_MD_FAILURES = 50


def _cell(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ")[:160]


def _rate(stats: Stats) -> str:
    """'87.3% [80.1–92.0%] (12/20)'."""
    return f"{pct(stats.pass_rate)} [{ci(stats)}] ({counts(stats)})"


class MarkdownReporter:
    """Summary table, category x target table, and the first failures."""

    def render(self, report: RunReport) -> RenderedReport:
        """Return report.md content."""
        report, unanswered = split_unanswered(report)
        lines = self._header(report)
        for name, what in unanswered:
            lines += [f"- **{name}: no result** ({what})"]
        for name, why in stopped_early(report):
            lines += [f"- **{name}: stopped early**, not every case was run ({why})"]
        lines += ["", *self._targets(report)]
        lines += self._categories(report)
        lines += self._breakdowns(report) + self._failures(report)
        return RenderedReport(filename=REPORT_FILE, content="\n".join(lines) + "\n")

    def _header(self, report: RunReport) -> list[str]:
        m = report.manifest
        judge = f"{m.judge.model} ({m.judge.prompt_version})" if m.judge else "none"
        banner = [f"> **{m.label}**", ""] if m.label else []
        return [
            f"# Evals report: {m.pack_name}",
            "",
            *banner,
            f"- Run: `{m.run_id}` · {m.created_at:%Y-%m-%d %H:%M UTC}",
            f"- Targets: {', '.join(m.targets)} · Repeats: {m.repeats} · Judge: {judge}",
            *([f"- System prompt: {m.system_prompt}"] if m.system_prompt else []),
            "",
        ]

    def _targets(self, report: RunReport) -> list[str]:
        lines = [
            "## Targets",
            "",
            "| Target | Pass rate | Margin of error (95% CI) | Passed | Failed | Errors "
            "| Skipped | Not answered | p50 | p95 | Cost / 1k req | Consistency |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for t in report.summary.targets:
            o = t.overall
            lines.append(
                f"| {t.target} | {pct(o.pass_rate)} | {ci(o)} | {o.passed} | {o.failed} "
                f"| {o.errors} | {o.skipped} | {o.not_answered} "
                f"| {ms(t.latency_p50_ms)} | {ms(t.latency_p95_ms)} "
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
                cells.append(_rate(stats) if stats else MISSING)
            lines.append(f"| {name} | " + " | ".join(cells) + " |")
        return [*lines, ""]

    def _breakdowns(self, report: RunReport) -> list[str]:
        targets = report.summary.targets
        lines: list[str] = []
        for b in breakdowns(report):
            lines += [
                f"## Pass rate by {b.key}",
                "",
                f"| {b.key.capitalize()} | " + " | ".join(t.target for t in targets) + " |",
                "|---|" + "---|" * len(targets),
            ]
            for value in b.values:
                cells = [
                    _rate(b.stats[(value, t.target)]) if (value, t.target) in b.stats else MISSING
                    for t in targets
                ]
                lines.append(f"| {_cell(value)} | " + " | ".join(cells) + " |")
            lines.append("")
        return lines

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
