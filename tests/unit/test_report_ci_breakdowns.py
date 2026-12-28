"""Wilson intervals, metadata breakdowns, and expected answer / quotes in the case view."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from tests.factories import make_result
from trellis_evals.adapters.reporting.html_reporter import HtmlReporter
from trellis_evals.adapters.reporting.json_reporter import JsonReporter
from trellis_evals.adapters.reporting.markdown_reporter import MarkdownReporter
from trellis_evals.domain.reports import RunManifest, RunReport, Stats, wilson_interval
from trellis_evals.domain.scoring import summarize_run


def test_wilson_interval_known_values() -> None:
    low, high = wilson_interval(8, 10)  # type: ignore[misc]
    assert low == pytest.approx(0.4902, abs=1e-4) and high == pytest.approx(0.9433, abs=1e-4)
    low, high = wilson_interval(0, 10)  # type: ignore[misc]
    assert low == 0 and high == pytest.approx(0.2775, abs=1e-4)
    assert wilson_interval(0, 0) is None
    assert Stats(total=4, passed=4).ci95 is not None


MANIFEST = RunManifest(
    run_id="r",
    pack_name="p",
    pack_ref="p.jsonl",
    targets=["t"],
    repeats=1,
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)
METADATA = {
    "a": {
        "topic": "cards",
        "language": "en",
        "expected_answer": "Seven working days.",
        "source": {"doc_id": "d", "quotes": ["First passage.", "Second passage."]},
    },
    "b": {
        "topic": "upi",
        "language": "hi",
        "expected_answer": "T+1",
        "source": {"doc_id": "d", "quote": "One passage."},
    },
}


def report() -> RunReport:
    results = [make_result("a", passed=False), make_result("b")]
    return RunReport(
        manifest=MANIFEST,
        summary=summarize_run(MANIFEST, results, METADATA),
        results=results,
        case_metadata=METADATA,
    )


def test_breakdowns_and_ci_in_every_report() -> None:
    summary = report().summary.targets[0]
    assert set(summary.by_metadata) == {"topic", "language"}
    assert summary.by_metadata["topic"]["cards"].failed == 1

    md = MarkdownReporter().render(report()).content
    assert "## Pass rate by topic" in md and "## Pass rate by language" in md
    assert "95% CI" in md and "[" in md

    html = HtmlReporter().render(report()).content
    assert "Pass rate by topic" in html and "95% CI" in html
    assert "Expected answer" in html and "Seven working days." in html
    assert "First passage." in html and "Second passage." in html

    data = json.loads(JsonReporter().render(report()).content)
    target = data["summary"]["targets"][0]
    assert target["pass_rate_ci95"] is not None
    assert target["by_metadata_pass_rate"]["topic"]["upi"]["pass_rate"] == 1.0
