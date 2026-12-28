"""review-import: decisions are checked as a whole, shown first, and saved only on request."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from tests.data.test_verification import case
from trellis_data.domain.errors import ReviewError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.quality.adapters.csv_review import CsvReviewSheet
from trellis_data.quality.cross_check import run_order
from trellis_data.quality.crosscheck import CaseOutcome, ReviewRow
from trellis_data.quality.export_review import ExportReview
from trellis_data.quality.import_review import ImportReview


class Cases:
    def __init__(self, cases: list[DraftCase]) -> None:
        self.stored = cases
        self.saves = 0

    def load(self, domain: str) -> list[DraftCase]:
        return list(self.stored)

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:
        self.stored, self.saves = list(cases), self.saves + 1


def row(source: DraftCase, decision: str = "", note: str = "") -> ReviewRow:
    return ReviewRow(
        source.id, "t", source.question, source.expected_answer, "q", {}, [], decision, note
    )


def setup(tmp_path: Path) -> tuple[Cases, CsvReviewSheet]:
    return Cases([case(f"c-{i}") for i in range(5)]), CsvReviewSheet(tmp_path / "review.csv")


def test_decisions_are_applied_only_with_apply(tmp_path: Path) -> None:
    store, sheet = setup(tmp_path)
    c = store.stored
    edited = replace(row(c[1], "Edit", "clearer"), question="A clearer question?")
    note_only = row(c[3], "edit", "fix the quote")
    sheet.write([row(c[0], "accept"), edited, row(c[2], "reject"), note_only, row(c[4])], [])
    use_case = ImportReview(sheet, store)

    shown = use_case.execute("demo")
    assert store.saves == 0
    assert (shown.accepted, shown.rejected, shown.undecided) == (["c-0"], ["c-2"], 1)
    assert shown.edited == {"c-1": ["question"]}
    assert shown.needs_manual_edit == {"c-3": "fix the quote"}

    use_case.execute("demo", apply=True)
    by_id = {x.id: x for x in store.stored}
    assert [by_id[f"c-{i}"].review_status.value for i in range(5)] == [
        "accepted",
        "edited",
        "rejected",
        "unreviewed",
        "unreviewed",
    ]
    assert by_id["c-1"].question == "A clearer question?"
    assert "c-2" not in {x.id for x in run_order(store.stored, seed=1)}  # no quota on rejects


def test_importing_the_same_sheet_twice_changes_nothing_more(tmp_path: Path) -> None:
    store, sheet = setup(tmp_path)
    sheet.write([replace(row(store.stored[0], "edit"), question="Changed question?")], [])
    ImportReview(sheet, store).execute("demo", apply=True)
    again = ImportReview(sheet, store).execute("demo", apply=True)
    assert again.total == 0 and again.needs_manual_edit == {}


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ({"case_id": "nope"}, "unknown case"),
        ({"my_decision": "maybe"}, "unknown decision"),
        ({"my_decision": "edit", "question": " "}, "can't be empty"),
    ],
)
def test_a_bad_row_stops_the_whole_import(
    tmp_path: Path, bad: dict[str, str], message: str
) -> None:
    store, sheet = setup(tmp_path)
    good = row(store.stored[0], "accept")
    sheet.write([good, replace(row(store.stored[1], "accept"), **bad)], [])
    with pytest.raises(ReviewError, match=message):
        ImportReview(sheet, store).execute("demo", apply=True)
    assert store.saves == 0


def test_exporting_again_keeps_edits_not_imported_yet(tmp_path: Path) -> None:
    store, sheet = setup(tmp_path)
    first = store.stored[0]
    sheet.write([replace(row(first, "edit"), question="My edited question?")], [])

    class Done(CaseOutcome):
        @property
        def complete(self) -> bool:
            return True

    ExportReview(sheet, seed=1, unflagged_share=1.0).execute([Done(first, {}, {})], [])
    assert sheet.read()[0].question == "My edited question?"
    assert ReviewStatus.UNREVIEWED is first.review_status


def test_a_case_that_fails_verification_cannot_be_accepted(tmp_path: Path) -> None:
    store, sheet = setup(tmp_path)
    sheet.write([row(store.stored[0], "accept"), row(store.stored[1], "reject")], [])
    with pytest.raises(ReviewError, match="fail verification: c-0"):
        ImportReview(sheet, store, lambda *_: {"c-0", "c-1"}).execute("demo", apply=True)
    assert store.saves == 0
    ImportReview(sheet, store, lambda *_: {"c-1", "c-4"}).execute("demo", apply=True)
    assert store.saves == 1  # rejecting a broken case is fine
