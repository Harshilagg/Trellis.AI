"""Regrading saved answers, judge outages, and targets that never answered."""

import json
from pathlib import Path

import pytest

from tests.factories import make_result
from tests.unit.test_report_ci_breakdowns import MANIFEST
from trellis_core.domain.enums import Verdict
from trellis_core.domain.errors import ConfigError
from trellis_core.domain.reports import RunReport
from trellis_core.domain.results import GradeResult, GraderOutcome
from trellis_core.engine.run_evaluation import RunRequest, is_done
from trellis_core.reporting.html_reporter import HtmlReporter
from trellis_core.reporting.markdown_reporter import MarkdownReporter
from trellis_core.stats.scoring import latest_per_key, summarize_run
from trellis_evals.container import Container


def _pack(path: Path, wanted: str) -> Path:
    grader = {"type": "contains_any", "params": {"values": [wanted]}}
    rows = [{"id": i, "category": "groundedness", "input": "Hi", "graders": [grader]} for i in "ab"]
    path.write_text("\n".join(json.dumps(r) for r in rows), "utf-8")
    return path


async def test_regrade_uses_saved_answers_only(container: Container, tmp_path: Path) -> None:
    pack = _pack(tmp_path / "p.jsonl", "no such words in the answer")
    request = RunRequest(pack_ref=str(pack), target_names=("mock",), run_id="r")
    await container.run_evaluation().execute(request)
    store = container.result_store()
    answer = store.load_results("r")[0].answer or ""
    _pack(pack, answer[:5])

    use_case = container.regrade_run()
    assert use_case.plan("r", {"a"}) == (1, 0)
    [(before, after)] = await use_case.execute("r", {"a"})
    assert (before.verdict, after.verdict) == (Verdict.FAILED, Verdict.PASSED)
    assert after.answer == before.answer
    assert len(store.load_results("r")) == 3  # the first grades are kept
    latest = {r.case_id: r.verdict for r in latest_per_key(store.load_results("r"))}
    assert latest == {"a": Verdict.PASSED, "b": Verdict.FAILED}
    with pytest.raises(ConfigError, match="zzz"):
        await use_case.execute("r", {"zzz"})


def test_a_judge_outage_is_never_a_pass() -> None:
    ok = GraderOutcome(grader="regex_match", result=GradeResult.ok())
    bad = GraderOutcome(grader="regex_match", result=GradeResult.fail("no"))
    outage = GraderOutcome(grader="llm_judge", result=GradeResult.skip("judge error: 503"))
    no_judge = GraderOutcome(grader="llm_judge", result=GradeResult.skip("no judge configured"))

    def verdict(*grades: GraderOutcome) -> Verdict:
        return make_result("a").model_copy(update={"grades": list(grades)}).verdict

    assert verdict(ok, outage) is Verdict.SKIPPED
    assert verdict(bad, outage) is Verdict.FAILED
    assert verdict(ok, no_judge) is Verdict.PASSED
    assert verdict(ok, outage.model_copy(update={"optional": True})) is Verdict.PASSED
    assert not is_done(make_result("a").model_copy(update={"grades": [ok, outage]}))


def test_reports_leave_out_targets_that_never_answered() -> None:
    down = make_result("a").model_copy(
        update={"target": "down", "answer": None, "error": "HTTP 404", "grades": []}
    )
    manifest = MANIFEST.model_copy(update={"targets": ["t", "down", "later"]})
    results = [make_result("a").model_copy(update={"target": "t"}), down]
    report = RunReport(manifest=manifest, summary=summarize_run(manifest, results), results=results)
    for reporter in (HtmlReporter(), MarkdownReporter()):
        text = reporter.render(report).content
        assert "all 1 requests failed" in text and "not run yet" in text
        assert "100.0%" in text and ">0.0%" not in text and "| 0.0%" not in text
        assert "Margin of error" in text
