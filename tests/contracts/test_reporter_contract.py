"""Liskov contract: every Reporter renders any RunReport (including empty / unicode / HTML)."""

from datetime import UTC, datetime

import pytest

from tests.factories import make_result
from trellis_evals.adapters.reporting import BUILTIN_REPORTERS
from trellis_evals.domain.ports import Reporter
from trellis_evals.domain.reports import RenderedReport, RunManifest, RunReport
from trellis_evals.domain.scoring import summarize_run

MANIFEST = RunManifest(
    run_id="r",
    pack_name="p",
    pack_ref="p.jsonl",
    targets=["t", "u"],
    repeats=2,
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)


def _report(results) -> RunReport:  # type: ignore[no-untyped-def]
    return RunReport(
        manifest=MANIFEST,
        summary=summarize_run(MANIFEST, results),
        results=results,
        case_inputs={"a": "<script>alert(1)</script> नमस्ते | pipe"},
    )


REPORTS = {
    "empty": _report([]),
    "mixed": _report(
        [
            make_result("a", passed=False),
            make_result("b", target="u"),
            make_result("c", error="timeout"),
            make_result("d", passed=None),
        ]
    ),
}


@pytest.mark.parametrize(
    ("name", "build"), BUILTIN_REPORTERS, ids=[n for n, _ in BUILTIN_REPORTERS]
)
@pytest.mark.parametrize("report", REPORTS.values(), ids=REPORTS.keys())
def test_reporter_contract(name: str, build, report: RunReport) -> None:  # type: ignore[no-untyped-def]
    reporter = build()
    assert isinstance(reporter, Reporter)
    rendered = reporter.render(report)
    assert isinstance(rendered, RenderedReport)
    assert rendered.filename and rendered.content
    assert "<script>alert(1)</script>" not in rendered.content  # escaped or omitted
