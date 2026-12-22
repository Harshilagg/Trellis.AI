"""CalibrateJudge use case: how often does the LLM judge agree with human labels?"""

from __future__ import annotations

from trellis_evals.domain.agreement import agreement_stats
from trellis_evals.domain.models import CaseKey, CaseResult
from trellis_evals.domain.ports import LabelSource, ResultStore
from trellis_evals.domain.reports import AgreementStats
from trellis_evals.domain.scoring import latest_per_key


def judge_verdict(result: CaseResult, judge_grader: str) -> bool | None:
    """Combined verdict of all judge graders on a result; None if none decided."""
    decided = [
        g.result.passed
        for g in result.grades
        if g.grader == judge_grader and g.result.passed is not None
    ]
    return all(decided) if decided else None


class CalibrateJudge:
    """Pairs each human label with the judge's verdict on the same answer, then scores them."""

    def __init__(self, store: ResultStore, labels: LabelSource, judge_grader: str) -> None:
        self._store = store
        self._labels = labels
        self._judge_grader = judge_grader

    def execute(self, run_id: str, labels_ref: str) -> AgreementStats:
        """Return agreement %, Cohen's kappa and the confusion counts."""
        results = {r.key: r for r in latest_per_key(self._store.load_results(run_id))}
        pairs: list[tuple[bool, bool]] = []
        unmatched = 0
        for label in self._labels.load(labels_ref):
            key = CaseKey(case_id=label.case_id, target=label.target, repeat=label.repeat)
            result = results.get(key)
            verdict = judge_verdict(result, self._judge_grader) if result else None
            if verdict is None:
                unmatched += 1
            else:
                pairs.append((verdict, label.passed))
        return agreement_stats(pairs, unmatched=unmatched)
