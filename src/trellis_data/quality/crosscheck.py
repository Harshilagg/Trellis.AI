"""Cross-check: answers from three independent models, graded by each case's own graders.

Flags (computed only once all three models have an answer with every grader decided):
- too_easy:        all three models pass.
- suspect_key:     all three fail, with the same set of failing graders.
- judge_disagrees: for at least one model, the code graders and the llm_judge disagree.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import Field

from trellis_core.domain.cases import Frozen, GraderSpec
from trellis_data.domain.models import DraftCase

LLM_JUDGE = "llm_judge"
CROSS_CHECK_MODELS = 3


class Flag(StrEnum):
    """Review flags raised by the cross-check."""

    TOO_EASY = "too_easy"
    SUSPECT_KEY = "suspect_key"
    JUDGE_DISAGREES = "judge_disagrees"


def fingerprint(value: object) -> str:
    """Short stable hash, used to notice when a case's question or graders change."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def question_hash(case: DraftCase) -> str:
    """Answers are reused only while the question is unchanged."""
    return fingerprint(case.question)


def graders_hash(graders: Sequence[GraderSpec]) -> str:
    """Grades are reused only while the graders are unchanged."""
    return fingerprint([g.model_dump(mode="json") for g in graders])


class AnswerRecord(Frozen):
    """One model's answer to one case."""

    case_id: str
    model: str
    question_hash: str
    answer: str


class GradeRecord(Frozen):
    """Per-grader results (None = not decided yet, e.g. judge capped) for one answer."""

    case_id: str
    model: str
    graders_hash: str
    results: list[bool | None]
    # positions of graders that never decide the outcome
    optional: list[int] = Field(default_factory=list)

    @property
    def complete(self) -> bool:
        """Every grader decided."""
        return all(r is not None for r in self.results)

    @property
    def passed(self) -> bool:
        """All required graders passed (all-must-pass, like trellis_evals)."""
        required = [r for i, r in enumerate(self.results) if i not in self.optional]
        return self.complete and all(required)


def case_flags(graders: Sequence[GraderSpec], grades: Sequence[GradeRecord]) -> list[Flag]:
    """Flags for one case from its three complete grade records."""
    flags: list[Flag] = []
    if all(g.passed for g in grades):
        flags.append(Flag.TOO_EASY)
    required = {i for i, g in enumerate(graders) if not g.optional}
    failing = [frozenset(i for i in required if g.results[i] is False) for g in grades]
    if all(failing) and len(set(failing)) == 1:
        flags.append(Flag.SUSPECT_KEY)
    judge_at = [i for i, g in enumerate(graders) if g.type == LLM_JUDGE and i in required]
    code_at = [i for i, g in enumerate(graders) if g.type != LLM_JUDGE and i in required]
    if judge_at and code_at:
        for grade in grades:
            code_pass = all(grade.results[i] for i in code_at)
            judge_pass = all(grade.results[i] for i in judge_at)
            if code_pass != judge_pass:
                flags.append(Flag.JUDGE_DISAGREES)
                break
    return flags


@dataclass(frozen=True)
class CaseOutcome:
    """Cross-check result for one case (complete only when all three models are graded)."""

    case: DraftCase
    grades: Mapping[str, GradeRecord]  # model name -> latest grade
    answers: Mapping[str, str]  # model name -> answer
    flags: list[Flag] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """All three models answered and graded."""
        return len(self.grades) == CROSS_CHECK_MODELS and all(
            g.complete for g in self.grades.values()
        )


@dataclass(frozen=True)
class CrossCheckSummary:
    """What a run did and where the whole domain stands."""

    outcomes: list[CaseOutcome]
    models: list[str]
    calls: dict[str, int]  # model/judge name -> requests made this run
    capped: list[str]  # models that hit their daily cap this run
    failures: int  # calls that failed after retries (left pending)

    @property
    def complete(self) -> list[CaseOutcome]:
        """Fully graded cases."""
        return [o for o in self.outcomes if o.complete]


def outcome_of(
    case: DraftCase,
    models: Sequence[str],
    answers: Mapping[tuple[str, str], AnswerRecord],
    grades: Mapping[tuple[str, str], GradeRecord],
) -> CaseOutcome:
    """Where one case stands, using only answers and grades that still match its content."""
    current_q, current_g = question_hash(case), graders_hash(case.graders)
    model_grades: dict[str, GradeRecord] = {}
    model_answers: dict[str, str] = {}
    for model in models:
        answer = answers.get((case.id, model))
        grade = grades.get((case.id, model))
        if answer is None or answer.question_hash != current_q:
            continue
        model_answers[model] = answer.answer
        if grade is not None and grade.graders_hash == current_g:
            model_grades[model] = grade
    outcome = CaseOutcome(case=case, grades=model_grades, answers=model_answers)
    if not outcome.complete:
        return outcome
    ordered = [model_grades[m] for m in models]
    return CaseOutcome(case, model_grades, model_answers, case_flags(case.graders, ordered))


REVIEW_DECISIONS = ("accept", "edit", "reject")


@dataclass(frozen=True)
class ReviewRow:
    """One row of data/review/review.csv."""

    case_id: str
    topic: str
    question: str
    expected_answer: str
    quote: str
    answers: dict[str, str]  # model name -> truncated answer
    flags: list[str]
    my_decision: str = ""
    my_note: str = ""
    source: str = ""  # where the quote is from


def truncate(text: str, limit: int) -> str:
    """Shorten to limit characters, on a word boundary, with an ellipsis."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"
