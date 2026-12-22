"""JsonReporter: summary.json, the machine-readable run summary (for CI and dashboards)."""

from __future__ import annotations

import json

from trellis_evals.domain.reports import RenderedReport, RunReport

SUMMARY_FILE = "summary.json"


class JsonReporter:
    """Renders manifest + summary (including computed pass rates) as JSON."""

    def render(self, report: RunReport) -> RenderedReport:
        """Return summary.json content."""
        targets = []
        for target in report.summary.targets:
            data = target.model_dump(mode="json")
            data["pass_rate"] = target.overall.pass_rate
            data["by_category_pass_rate"] = {
                name: stats.pass_rate for name, stats in target.by_category.items()
            }
            targets.append(data)
        payload = {
            "manifest": report.manifest.model_dump(mode="json"),
            "summary": {**report.summary.model_dump(mode="json"), "targets": targets},
        }
        content = json.dumps(payload, indent=2, ensure_ascii=False)
        return RenderedReport(filename=SUMMARY_FILE, content=content)
