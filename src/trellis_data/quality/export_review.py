"""Use case: write data/review/review.csv (all flagged cases + a seeded share of the rest)."""

from __future__ import annotations

import random
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace

from trellis_data.domain.errors import ReviewError
from trellis_data.domain.models import ReviewStatus
from trellis_data.ports import CaseStore, CrossCheckStore, ReviewSheet
from trellis_data.quality.crosscheck import CaseOutcome, ReviewRow, outcome_of, truncate

ANSWER_CHARS = 400


class ExportReview:
    """Build review rows from cross-check outcomes, keeping any decisions already made."""

    def __init__(self, sheet: ReviewSheet, seed: int, unflagged_share: float = 0.2) -> None:
        self._sheet = sheet
        self._seed = seed
        self._share = unflagged_share

    def execute(self, outcomes: Sequence[CaseOutcome], models: Sequence[str]) -> tuple[str, int]:
        """Write the sheet; return (path, rows written)."""
        complete = [o for o in outcomes if o.complete]
        flagged = [o for o in complete if o.flags]
        rest = sorted((o for o in complete if not o.flags), key=lambda o: o.case.id)
        sample = random.Random(self._seed).sample(rest, k=round(len(rest) * self._share))
        chosen = sorted([*flagged, *sample], key=lambda o: o.case.id)
        previous = {row.case_id: row for row in self._sheet.read()}
        rows = []
        for outcome in chosen:
            row = review_row(outcome, models)
            old = previous.get(row.case_id)
            if old is not None:
                row = replace(row, my_decision=old.my_decision, my_note=old.my_note)
                if old.my_decision.lower() == "edit":  # keep edits not imported yet
                    row = replace(
                        row,
                        question=old.question,
                        expected_answer=old.expected_answer,
                        quote=old.quote,
                    )
            rows.append(row)
        return self._sheet.write(rows, models), len(rows)


def review_row(
    outcome: CaseOutcome, models: Sequence[str], titles: Mapping[str, str] | None = None
) -> ReviewRow:
    """One sheet row: the case, the models' shortened answers and the flags."""
    case = outcome.case
    doc = case.source.doc_id
    return ReviewRow(
        case_id=case.id,
        topic=case.category,
        question=case.question,
        expected_answer=case.expected_answer,
        quote=" … ".join(case.source.passages),
        answers={m: truncate(outcome.answers.get(m, ""), ANSWER_CHARS) for m in models},
        flags=[f.value for f in outcome.flags]
        or (["sample"] if outcome.complete else ["not_cross_checked"]),
        source=f"{(titles or {}).get(doc, doc)}, section {case.source.section_id}",
    )


class ExportPackReview:
    """Write a separate sheet with the cases of one pack that nobody has reviewed yet."""

    def __init__(
        self,
        cases: CaseStore,
        store: CrossCheckStore,
        sheet: ReviewSheet,
        titles: Callable[[str], Mapping[str, str]] = lambda _: {},
    ) -> None:
        self._cases = cases
        self._store = store
        self._titles = titles
        self._sheet = sheet

    def execute(
        self, domain: str, pack_ids: Collection[str], models: Sequence[str], also: Collection[str]
    ) -> tuple[str, int]:
        """Write the sheet; `also` adds cases by id even if reviewed. Return (path, rows)."""
        if any(row.my_decision for row in self._sheet.read()):
            raise ReviewError("this sheet already has decisions; import it before replacing it")
        cases = {c.id: c for c in self._cases.load(domain)}
        unknown = sorted({*pack_ids, *also} - set(cases))
        if unknown:
            raise ReviewError(f"not in the {domain} cases: {', '.join(unknown[:10])}")
        answers, grades = self._store.answers(domain), self._store.grades(domain)
        titles = self._titles(domain)
        rows = [
            review_row(outcome_of(cases[i], models, answers, grades), models, titles)
            for i in sorted({*pack_ids, *also})
            if i in also or cases[i].review_status is ReviewStatus.UNREVIEWED
        ]
        return self._sheet.write(rows, models), len(rows)
