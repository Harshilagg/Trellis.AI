"""Use case: apply the decisions in review.csv (accept / edit / reject) to the stored cases.

- accept: marks the case accepted.
- edit:   takes the question and expected answer as you changed them in the sheet. A changed
          question is asked again in the next cross-check, because its stored answers no longer
          match. Quotes and graders can't be edited in a spreadsheet safely, so an edit row that
          changes nothing (only a note) is reported as needing a manual change.
- reject: keeps the case for the record, but out of packs and later cross-checks.
Rows without a decision are left alone. Any problem stops the import before anything is saved.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from trellis_data.domain.errors import ReviewError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.ports import CaseStore, ReviewSheet
from trellis_data.quality.crosscheck import REVIEW_DECISIONS, ReviewRow

STATUS = {
    "accept": ReviewStatus.ACCEPTED,
    "edit": ReviewStatus.EDITED,
    "reject": ReviewStatus.REJECTED,
}
EDITABLE = ("question", "expected_answer")


@dataclass(frozen=True)
class ReviewImport:
    """What the sheet changes: case ids per decision."""

    accepted: list[str] = field(default_factory=list)
    edited: dict[str, list[str]] = field(default_factory=dict)  # case id -> changed fields
    rejected: list[str] = field(default_factory=list)
    needs_manual_edit: dict[str, str] = field(default_factory=dict)  # case id -> your note
    undecided: int = 0

    @property
    def total(self) -> int:
        """Cases this import updates."""
        return len(self.accepted) + len(self.edited) + len(self.rejected)


class ImportReview:
    """Read the sheet, check it completely, then (only with apply=True) save."""

    def __init__(
        self,
        sheet: ReviewSheet,
        cases: CaseStore,
        failing: Callable[[str, Sequence[DraftCase]], set[str]] = lambda *_: set(),
    ) -> None:
        """failing: the ids that don't pass verification; those can't be accepted."""
        self._failing = failing
        self._sheet = sheet
        self._cases = cases

    def execute(self, domain: str, apply: bool = False) -> ReviewImport:
        """Return what changes; save it only if apply is set."""
        cases = {c.id: c for c in self._cases.load(domain)}
        rows = self._sheet.read()
        self._check(rows, cases)
        result = ReviewImport(undecided=sum(1 for r in rows if not r.my_decision))
        for row in rows:
            if row.my_decision:
                updated = self._apply(cases[row.case_id], row, result)
                if updated is not None:
                    cases[row.case_id] = updated
        failing = self._failing(domain, list(cases.values())) if result.total else set()
        refused = sorted(failing & {*result.accepted, *result.edited})
        if refused:
            raise ReviewError(f"these cases fail verification: {', '.join(refused[:10])}")
        if apply and result.total:
            self._cases.save(domain, list(cases.values()))
        return result

    @staticmethod
    def _check(rows: list[ReviewRow], cases: dict[str, DraftCase]) -> None:
        problems: list[str] = []
        seen: set[str] = set()
        for row in rows:
            if row.case_id not in cases:
                problems.append(f"{row.case_id or '(no id)'}: unknown case")
            if row.case_id in seen:
                problems.append(f"{row.case_id}: appears twice")
            seen.add(row.case_id)
            decision = row.my_decision.lower()
            if decision and decision not in REVIEW_DECISIONS:
                problems.append(f"{row.case_id}: unknown decision {row.my_decision!r}")
            if decision == "edit" and not (row.question.strip() and row.expected_answer.strip()):
                problems.append(f"{row.case_id}: question and expected answer can't be empty")
        if problems:
            more = f" (+{len(problems) - 10} more)" if len(problems) > 10 else ""
            raise ReviewError("review sheet: " + "; ".join(problems[:10]) + more)

    @staticmethod
    def _apply(case: DraftCase, row: ReviewRow, result: ReviewImport) -> DraftCase | None:
        decision = row.my_decision.lower()
        update: dict[str, str] = {}
        if decision == "edit":
            new = {name: str(getattr(row, name)).strip() for name in EDITABLE}
            update = {k: v for k, v in new.items() if v != str(getattr(case, k)).strip()}
            if not update:
                if case.review_status is not ReviewStatus.EDITED:
                    result.needs_manual_edit[case.id] = row.my_note
                return None
            result.edited[case.id] = sorted(update)
        elif decision == "accept":
            result.accepted.append(case.id)
        else:
            result.rejected.append(case.id)
        data = {
            **case.model_dump(),
            **update,
            "review_status": STATUS[decision],
            "review_note": row.my_note,
        }
        return DraftCase.model_validate(data)
