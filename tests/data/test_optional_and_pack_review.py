"""Optional graders (reported, never decisive) and the per-pack review sheet."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.data.test_verification import case as make_draft
from trellis_core.domain.cases import GraderSpec
from trellis_core.domain.enums import Category, Verdict
from trellis_core.domain.results import CaseResult, GradeResult, GraderOutcome
from trellis_data.domain.errors import ReviewError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.quality.adapters.crosscheck_store import JsonlCrossCheckStore
from trellis_data.quality.adapters.csv_review import CsvReviewSheet
from trellis_data.quality.crosscheck import Flag, GradeRecord, case_flags, graders_hash
from trellis_data.quality.export_review import ExportPackReview
from trellis_data.storage.jsonl_store import JsonlCaseStore


def _result(*grades: GraderOutcome) -> CaseResult:
    return CaseResult(
        case_id="a", category=Category.GROUNDEDNESS, target="t", repeat=0, answer="x",
        grades=list(grades), started_at=datetime(2026, 1, 1, tzinfo=UTC),
    )  # fmt: skip


def test_optional_grader_is_reported_but_never_decides() -> None:
    ok = GraderOutcome(grader="llm_judge", result=GradeResult.ok())
    bonus = GraderOutcome(grader="contains_any", result=GradeResult.fail("no"), optional=True)
    bad = GraderOutcome(grader="llm_judge", result=GradeResult.fail("no"))
    good_bonus = GraderOutcome(grader="contains_any", result=GradeResult.ok(), optional=True)
    assert _result(ok, bonus).verdict is Verdict.PASSED
    assert _result(ok, bonus).failed_grades() == []
    assert _result(bad, good_bonus).verdict is Verdict.FAILED


def test_optional_changes_the_hash_only_when_set() -> None:
    plain = GraderSpec(type="contains_any", params={"values": ["KFS"]})
    explicit = GraderSpec(type="contains_any", params={"values": ["KFS"]}, optional=False)
    bonus = GraderSpec(type="contains_any", params={"values": ["KFS"]}, optional=True)
    assert "optional" not in plain.model_dump(mode="json")
    assert graders_hash([plain]) == graders_hash([explicit]) != graders_hash([bonus])
    assert GraderSpec.model_validate(bonus.model_dump(mode="json")).optional


def test_cross_check_ignores_optional_misses() -> None:
    graders = [
        GraderSpec(type="contains_any", params={"values": ["KFS"]}, optional=True),
        GraderSpec(type="regex_absent", params={"pattern": "x"}),
    ]
    grades = [
        GradeRecord(case_id="a", model=m, graders_hash="h", results=[False, True], optional=[0])
        for m in "abc"
    ]
    assert all(g.passed for g in grades)
    assert case_flags(graders, grades) == [Flag.TOO_EASY]


def _export(tmp_path: Path, cases: list[DraftCase]) -> tuple[ExportPackReview, CsvReviewSheet]:
    store = JsonlCaseStore(tmp_path)
    store.save("bfsi", cases)
    sheet = CsvReviewSheet(tmp_path / "pack.csv")
    return ExportPackReview(store, JsonlCrossCheckStore(tmp_path / "cc"), sheet), sheet


def test_pack_sheet_lists_only_unreviewed_cases_of_the_pack(tmp_path: Path) -> None:
    done = make_draft("c-1").model_copy(update={"review_status": ReviewStatus.ACCEPTED})
    export, sheet = _export(tmp_path, [done, make_draft("c-2"), make_draft("c-3")])
    assert export.execute("bfsi", {"c-1", "c-2"}, ["m"], set())[1] == 1
    assert [r.case_id for r in sheet.read()] == ["c-2"]
    assert export.execute("bfsi", {"c-1", "c-2"}, ["m"], {"c-1"})[1] == 2


def test_pack_sheet_never_overwrites_decisions(tmp_path: Path) -> None:
    export, sheet = _export(tmp_path, [make_draft("c-2")])
    export.execute("bfsi", {"c-2"}, ["m"], set())
    path = tmp_path / "pack.csv"
    path.write_text(path.read_text("utf-8-sig").replace("sample,,", "sample,accept,"), "utf-8-sig")
    assert sheet.read()[0].my_decision == "accept"
    with pytest.raises(ReviewError, match="already has decisions"):
        export.execute("bfsi", {"c-2"}, ["m"], set())
