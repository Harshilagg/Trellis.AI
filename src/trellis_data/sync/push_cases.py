"""Use case: push tagged cases to the shared store."""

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
    update: list[StoredCase]
    unchanged: int
    remote_only: list[str]  # in the shared store but not here; never deleted
    old_layout: int  # cases that must be migrated before anything is pushed
    seen: Mapping[str, str]
    documents: Mapping[str, Mapping[str, Mapping[str, Any]]]  # collection -> id -> data

    @property
    def max_writes(self) -> int:
        """Upper bound: an update may also save the old version."""
        extra = sum(len(d) for d in self.documents.values())
        return len(self.create) + 2 * len(self.update) + extra


class PushCases:
    """Plan first, then apply exactly that plan."""

    def __init__(self, shared: SharedCaseRepository) -> None:
        self._shared = shared

    def plan(
        self,
        cases: Sequence[StoredCase],
        documents: Mapping[str, Mapping[str, Mapping[str, Any]]],
    ) -> PushPlan:
        """Compare the cases with what is stored, in either layout (reads only)."""
        flat = {c.id: c.record_hash for c in self._shared.flat_cases()}
        seen = {**flat, **self._shared.record_hashes()}
        changed = [c for c in cases if seen.get(c.id) != c.record_hash]
        return PushPlan(
            create=[c for c in changed if c.id not in seen],
            update=[c for c in changed if c.id in seen],
            unchanged=len(cases) - len(changed),
            remote_only=sorted(set(seen) - {c.id for c in cases}),
            old_layout=len(flat),
            seen=seen,
            documents=documents,
        )

    def apply(self, plan: PushPlan) -> None:
        """Write the plan. Stopping halfway is safe: run the push again to finish."""
        if plan.old_layout:
            raise StorageError("run `trellis data migrate-layout` before pushing")
        for collection, documents in plan.documents.items():
            self._shared.put_documents(collection, documents)
        self._shared.upsert_many([*plan.create, *plan.update], plan.seen)
        self._shared.write_summaries()
