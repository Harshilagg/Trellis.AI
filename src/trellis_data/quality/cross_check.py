"""Use case: answer each case with three models, grade with the case's own graders, flag.

Resumable: every answer and grade is stored as soon as it exists, so a killed run loses at
most the call in flight. A model that hits its daily cap is skipped for the rest of the run
(the others continue); answers whose judge is capped keep that grader pending.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable, Sequence

from trellis_core.domain.cases import TestCase
from trellis_data.domain.errors import DailyCapReached, ModelCallError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.packs.packing import to_test_case
from trellis_data.ports import CaseGrader, CaseStore, ChatModel, CrossCheckStore
from trellis_data.quality.crosscheck import (
    LLM_JUDGE,
    AnswerRecord,
    CaseOutcome,
    CrossCheckSummary,
    GradeRecord,
    case_flags,
    graders_hash,
    question_hash,
)

Progress = Callable[[str], None]


def run_order(cases: Sequence[DraftCase], seed: int) -> list[DraftCase]:
    """Seeded shuffle, so a partial run is a fair sample across topics. Rejected cases
    are skipped: no quota is spent on them."""
    ordered = sorted(cases, key=lambda c: c.id)
    random.Random(seed).shuffle(ordered)
    return [c for c in ordered if c.review_status is not ReviewStatus.REJECTED]


class CrossCheck:
    """Run (or resume) the cross-check for one domain."""

    def __init__(
        self,
        cases: CaseStore,
        store: CrossCheckStore,
        models: Sequence[ChatModel],
        judge_name: str,
        grader: CaseGrader,
        seed: int,
        progress: Progress = lambda _: None,
    ) -> None:
        self._cases = cases
        self._store = store
        self._models = list(models)
        self._judge_name = judge_name
        self._grader = grader
        self._seed = seed
        self._progress = progress

    def plan(self, domain: str, limit: int | None = None) -> dict[str, int]:
        """Dry run: requests this run would make per model (first attempts; retries extra)."""
        answers = self._store.answers(domain)
        grades = self._store.grades(domain)
        planned = {m.name: 0 for m in self._models} | {self._judge_name: 0}
        for case in run_order(self._cases.load(domain), self._seed)[:limit]:
            judges = [i for i, g in enumerate(case.graders) if g.type == LLM_JUDGE]
            for model in self._models:
                key = (case.id, model.name)
                answer = answers.get(key)
                if answer is None or answer.question_hash != question_hash(case):
                    planned[model.name] += 1
                    planned[self._judge_name] += len(judges)
                    continue
                grade = grades.get(key)
                if grade is None or grade.graders_hash != graders_hash(case.graders):
                    planned[self._judge_name] += len(judges)
                else:
                    planned[self._judge_name] += sum(grade.results[i] is None for i in judges)
        return planned

    def execute(self, domain: str, limit: int | None = None) -> CrossCheckSummary:
        """Work through the first `limit` cases of the run order (all if None)."""
        all_cases = self._cases.load(domain)
        todo = run_order(all_cases, self._seed)[:limit]
        answers = self._store.answers(domain)
        grades = self._store.grades(domain)
        calls = {m.name: 0 for m in self._models} | {self._judge_name: 0}
        capped: list[str] = []
        failures = 0
        for case in todo:
            test_case = to_test_case(case)
            for model in self._models:
                key = (case.id, model.name)
                answer = answers.get(key)
                if answer is None or answer.question_hash != question_hash(case):
                    if model.name in capped:
                        continue
                    calls[model.name] += 1
                    try:
                        text = asyncio.run(model.complete(test_case.messages()))
                    except DailyCapReached:
                        capped.append(model.name)
                        self._progress(f"{model.name}: daily cap reached, skipping it this run")
                        continue
                    except ModelCallError as exc:
                        failures += 1
                        self._progress(f"{case.id} {model.name}: call failed ({exc})")
                        continue
                    answer = AnswerRecord(
                        case_id=case.id,
                        model=model.name,
                        question_hash=question_hash(case),
                        answer=text,
                    )
                    self._store.add_answer(domain, answer)
                    answers[key] = answer
                grade = self._grade(case, test_case, answer, grades.get(key), capped, calls)
                if grade is not None:
                    self._store.add_grade(domain, grade)
                    grades[key] = grade
                    status = "pass" if grade.passed else ("fail" if grade.complete else "pending")
                    self._progress(f"{case.id} {model.name}: {status}")
        outcomes = [self._outcome(c, answers, grades) for c in all_cases]
        return CrossCheckSummary(
            outcomes=outcomes,
            models=[m.name for m in self._models],
            calls=calls,
            capped=capped,
            failures=failures,
        )

    def _grade(
        self,
        case: DraftCase,
        test_case: TestCase,
        answer: AnswerRecord,
        previous: GradeRecord | None,
        capped: list[str],
        calls: dict[str, int],
    ) -> GradeRecord | None:
        """Grade one answer, reusing decided results; None if nothing changed."""
        current = graders_hash(case.graders)
        if previous is not None and previous.graders_hash != current:
            previous = None
        if previous is not None and previous.complete:
            return None
        results: list[bool | None] = []
        for index, spec in enumerate(case.graders):
            if previous is not None and previous.results[index] is not None:
                results.append(previous.results[index])
                continue
            if spec.type == LLM_JUDGE:
                if self._judge_name in capped:
                    results.append(None)
                    continue
                calls[self._judge_name] += 1
            try:
                results.append(self._grader.grade(test_case, answer.answer, spec))
            except DailyCapReached:
                capped.append(self._judge_name)
                self._progress(f"{self._judge_name}: daily cap reached, judging resumes next run")
                results.append(None)
        if previous is not None and previous.results == results:
            return None
        return GradeRecord(
            case_id=case.id, model=answer.model, graders_hash=current, results=results
        )

    def _outcome(
        self,
        case: DraftCase,
        answers: dict[tuple[str, str], AnswerRecord],
        grades: dict[tuple[str, str], GradeRecord],
    ) -> CaseOutcome:
        current_q, current_g = question_hash(case), graders_hash(case.graders)
        model_grades: dict[str, GradeRecord] = {}
        model_answers: dict[str, str] = {}
        for model in self._models:
            answer = answers.get((case.id, model.name))
            grade = grades.get((case.id, model.name))
            if answer is None or answer.question_hash != current_q:
                continue
            model_answers[model.name] = answer.answer
            if grade is not None and grade.graders_hash == current_g:
                model_grades[model.name] = grade
        outcome = CaseOutcome(case=case, grades=model_grades, answers=model_answers)
        if not outcome.complete:
            return outcome
        ordered = [model_grades[m.name] for m in self._models]
        return CaseOutcome(case, model_grades, model_answers, case_flags(case.graders, ordered))
