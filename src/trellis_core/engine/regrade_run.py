"""RegradeRun use case: apply a pack's current graders to answers a run already has."""

from __future__ import annotations

from collections.abc import Collection

from trellis_core.domain.errors import ConfigError
from trellis_core.domain.results import CaseResult
from trellis_core.engine.case_executor import PreparedCase, grade_answer
from trellis_core.engine.run_evaluation import JUDGE_GRADER
from trellis_core.engine.validate_pack import ValidatePack
from trellis_core.ports.evaluation import ResultStore
from trellis_core.stats.scoring import latest_per_key


class RegradeRun:
    """Never calls a target. New grades are appended; the earlier ones stay in the file."""

    def __init__(self, validator: ValidatePack, store: ResultStore) -> None:
        self._validator = validator
        self._store = store

    def _select(
        self, run_id: str, case_ids: Collection[str]
    ) -> list[tuple[CaseResult, PreparedCase]]:
        manifest = self._store.load_manifest(run_id)
        _, prepared = self._validator.prepare(manifest.pack_ref)
        by_id = {p.case.id: p for p in prepared}
        unknown = sorted(set(case_ids) - set(by_id))
        if unknown:
            raise ConfigError(f"not in the run's pack: {', '.join(unknown)}")
        return [
            (r, by_id[r.case_id])
            for r in latest_per_key(self._store.load_results(run_id))
            if r.case_id in case_ids and r.answer is not None
        ]

    def plan(self, run_id: str, case_ids: Collection[str]) -> tuple[int, int]:
        """(saved answers, judge verdicts needed at most)."""
        chosen = self._select(run_id, case_ids)
        judged = sum(s.type == JUDGE_GRADER for _, p in chosen for s, _ in p.graders)
        return len(chosen), judged

    async def execute(
        self, run_id: str, case_ids: Collection[str]
    ) -> list[tuple[CaseResult, CaseResult]]:
        """Regrade one answer at a time; return (before, after) for each."""
        changes = []
        for before, prepared in self._select(run_id, case_ids):
            grades = await grade_answer(prepared, before.answer or "", before.trace)
            after = before.model_copy(update={"grades": grades})
            self._store.append(run_id, after)
            changes.append((before, after))
        return changes
