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
from trellis_data.storage.shared_cases import MemoryCases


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
    store = MemoryCases([c.model_copy(update={"domain": "bfsi"}) for c in cases])
    sheet = CsvReviewSheet(tmp_path / "pack.csv")
    return ExportPackReview(store, JsonlCrossCheckStore(tmp_path / "cc"), sheet), sheet


def test_pack_sheet_lists_only_unreviewed_cases_of_the_pack(tmp_path: Path) -> None:
    done = make_draft("c-1").model_copy(update={"review_status": ReviewStatus.ACCEPTED})
    export, sheet = _export(tmp_path, [done, make_draft("c-2"), make_draft("c-3")])
    assert export.execute("bfsi", {"c-1", "c-2"}, ["m"], set())[1] == 1
    assert [(r.case_id, r.flags) for r in sheet.read()] == [("c-2", ["not_cross_checked"])]
    assert ", section " in (tmp_path / "pack.csv").read_text("utf-8-sig")
    assert export.execute("bfsi", {"c-1", "c-2"}, ["m"], {"c-1"})[1] == 2


def test_pack_sheet_never_overwrites_decisions(tmp_path: Path) -> None:
    export, sheet = _export(tmp_path, [make_draft("c-2")])
    export.execute("bfsi", {"c-2"}, ["m"], set())
    path = tmp_path / "pack.csv"
    path.write_text(
        path.read_text("utf-8-sig").replace("not_cross_checked,,", "not_cross_checked,accept,"),
        "utf-8-sig",
    )
    assert sheet.read()[0].my_decision == "accept"
    with pytest.raises(ReviewError, match="already has decisions"):
        export.execute("bfsi", {"c-2"}, ["m"], set())


def test_public_sample_never_includes_a_confidential_source() -> None:
    from tests.data.test_verification import config
    from trellis_data.packs.build_packs import BuildPublicSample

    base = config()
    flagged = base.documents[0].model_copy(update={"flags": ["confidential_source"]})
    hidden = base.model_copy(update={"documents": [flagged, *base.documents[1:]]})

    class Stub:
        def __init__(self, value: object) -> None:
            self.value = value

        def load(self, domain: str) -> object:
            return self.value

    drafts = [make_draft("c-1", source={"doc_id": flagged.doc_id, "section_id": "1", "quote": "x"})]
    build = BuildPublicSample(Stub(hidden), Stub(drafts), {}, 1)  # type: ignore[arg-type]
    assert build.execute("demo", 5) == []
    open_build = BuildPublicSample(Stub(base), Stub(drafts), {}, 1)  # type: ignore[arg-type]
    assert [c.id for c in open_build.execute("demo", 5)] == ["c-1"]
