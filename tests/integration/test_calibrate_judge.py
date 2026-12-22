from pathlib import Path

from tests.factories import FIXED_TIME
from trellis_evals.adapters.storage.csv_label_reader import CsvLabelSource
from trellis_evals.adapters.storage.jsonl_result_store import JsonlResultStore
from trellis_evals.application.calibrate_judge import CalibrateJudge
from trellis_evals.domain.enums import Category
from trellis_evals.domain.models import CaseResult, GradeResult, GraderOutcome
from trellis_evals.domain.reports import RunManifest


def judged(case_id: str, passed: bool | None) -> CaseResult:
    grade = GradeResult(passed=passed, score=1.0 if passed else 0.0, reason="j")
    return CaseResult(
        case_id=case_id,
        category=Category.GROUNDEDNESS,
        target="t",
        repeat=0,
        answer="a",
        started_at=FIXED_TIME,
        grades=[
            GraderOutcome(grader="no_pii", result=GradeResult.ok()),
            GraderOutcome(grader="llm_judge", result=grade),
        ],
    )


def test_calibration_matches_labels_to_judge_verdicts(tmp_path: Path) -> None:
    store = JsonlResultStore(tmp_path)
    store.create_run(
        RunManifest(
            run_id="r", pack_name="p", pack_ref="p", targets=["t"], repeats=1, created_at=FIXED_TIME
        )
    )
    for case_id, verdict in [("a", True), ("b", True), ("c", False), ("d", False), ("e", None)]:
        store.append("r", judged(case_id, verdict))
    labels = tmp_path / "labels.csv"
    labels.write_text("case_id,target,passed\na,t,1\nb,t,0\nc,t,0\nd,t,0\ne,t,1\nzz,t,1\n", "utf-8")

    stats = CalibrateJudge(store, CsvLabelSource(), "llm_judge").execute("r", str(labels))

    assert stats.n == 4
    assert stats.agreement == 0.75
    assert stats.false_positive == 1  # judge passed b, human failed it
    assert stats.unmatched_labels == 2  # e was skipped by the judge; zz is not in the run
    assert stats.cohens_kappa is not None and 0 < stats.cohens_kappa < 1
