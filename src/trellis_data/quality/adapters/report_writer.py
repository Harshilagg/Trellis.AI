"""Writes verification reports as Markdown and JSON under data/interim/<domain>/."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from trellis_data.quality.verification import Severity, VerificationReport


def render_markdown(report: VerificationReport) -> str:
    """Human-readable verification report."""
    status = "PASS" if report.ok else "FAIL"
    lines = [
        f"# Verification report: {report.domain}",
        "",
        f"**{status}** - {report.cases} cases, {len(report.errors)} errors in "
        f"{len(report.failing_cases)} cases, "
        f"{sum(i.severity is Severity.WARNING for i in report.issues)} warnings.",
        "",
        "## Mix",
        "",
        "| Slice | Cases | Share | Target | OK |",
        "|---|---|---|---|---|",
    ]
    for row in report.mix:
        verdict = "n/a (partial)" if not row.enforced else ("yes" if row.within else "NO")
        name = row.name.replace("|", "\\|")
        lines.append(f"| {name} | {row.count} | {row.share:.0%} | {row.target:.0%} | {verdict} |")
    lines += ["", "## Errors by check", ""]
    lines += [f"- {check}: {n}" for check, n in sorted(report.by_check.items())] or ["- none"]
    lines += ["", "## Citations by document", ""]
    lines += [f"- {doc}: {n}" for doc, n in report.cited_documents.items()]
    lines += ["", "## Issues", ""]
    if not report.issues:
        lines.append("None.")
    else:
        lines += ["| Severity | Case | Check | Detail |", "|---|---|---|---|"]
        order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
        for issue in sorted(report.issues, key=lambda i: (order[i.severity], i.case_id)):
            detail = issue.message.replace("|", "\\|")
            lines.append(f"| {issue.severity} | {issue.case_id} | {issue.check} | {detail} |")
    return "\n".join(lines) + "\n"


class FileReportWriter:
    """ReportWriter producing verification.md and verification.json."""

    def __init__(self, interim: Path) -> None:
        self._interim = interim

    def write(self, report: VerificationReport) -> None:
        """Write both files for the report's domain."""
        folder = self._interim / report.domain
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "verification.md").write_text(render_markdown(report), "utf-8")
        payload = asdict(report) | {"ok": report.ok}
        (folder / "verification.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False, default=str), "utf-8"
        )
