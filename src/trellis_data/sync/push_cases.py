"""Use case: add new cases to the shared store."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import StoredCase
from trellis_data.ports import SharedCaseRepository


@dataclass(frozen=True)
class PushPlan:
    """What a push would do. Making a plan writes nothing."""

    create: list[StoredCase]
    differ: list[str]  # stored with other content; a push never overwrites those
    unchanged: int
    seen: Mapping[str, str]
    documents: Mapping[str, Mapping[str, Mapping[str, Any]]]  # collection -> id -> data

    @property
    def max_writes(self) -> int:
        """How many documents it writes, besides counters and summaries."""
        return len(self.create) + sum(len(d) for d in self.documents.values())


class PushCases:
    """Plan first, then apply exactly that plan."""

    def __init__(self, shared: SharedCaseRepository) -> None:
        self._shared = shared

    def plan(
        self,
        cases: Sequence[StoredCase],
        documents: Mapping[str, Mapping[str, Mapping[str, Any]]],
    ) -> PushPlan:
        """Compare the cases with what is stored (reads only)."""
        seen = self._shared.record_hashes()
        changed = [c for c in cases if seen.get(c.id) != c.record_hash]
        return PushPlan(
            create=[c for c in changed if c.id not in seen],
            differ=[c.id for c in changed if c.id in seen],
            unchanged=len(cases) - len(changed),
            seen=seen,
            documents=documents,
        )

    def apply(self, plan: PushPlan) -> None:
        """Write the plan, then read it back. Stopping halfway is safe: push again to finish."""
        if plan.differ:
            raise StorageError(f"already stored with other content: {plan.differ[:10]}")
        for collection, documents in plan.documents.items():
            self._shared.put_documents(collection, documents)
        self._shared.upsert_many(plan.create, plan.seen)
        self._shared.write_summaries()
        stored = self._shared.get([c.id for c in plan.create])
        wrong = [c.id for c in plan.create if stored.get(c.id) != c]
        if wrong:
            raise StorageError(f"these cases did not read back the same: {wrong[:10]}")
