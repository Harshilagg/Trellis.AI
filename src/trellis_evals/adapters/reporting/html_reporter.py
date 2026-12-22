"""HtmlReporter: report.html, a single self-contained page rendered with Jinja2."""

from __future__ import annotations

from jinja2 import Environment, PackageLoader, select_autoescape

from trellis_evals.adapters.reporting import _view
from trellis_evals.domain.reports import RenderedReport, RunReport

REPORT_FILE = "report.html"


class HtmlReporter:
    """Pass rate per target, category x target table, latency, cost, consistency, failures."""

    def __init__(self) -> None:
        self._env = Environment(
            loader=PackageLoader("trellis_evals.adapters.reporting", "templates"),
            autoescape=select_autoescape(["html"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self._env.filters.update(pct=_view.pct, ms=_view.ms, usd=_view.usd)

    def render(self, report: RunReport) -> RenderedReport:
        """Return report.html content."""
        template = self._env.get_template("report.html")
        content = template.render(
            report=report,
            manifest=report.manifest,
            targets=report.summary.targets,
            categories=_view.categories(report),
            category_stats=_view.category_stats,
            counts=_view.counts,
            failures=_view.failures(report),
            heat=_heat_class,
        )
        return RenderedReport(filename=REPORT_FILE, content=content)


def _heat_class(rate: float | None) -> str:
    """CSS class for a pass-rate cell."""
    if rate is None:
        return "na"
    if rate >= 0.9:
        return "good"
    if rate >= 0.7:
        return "warn"
    return "bad"
