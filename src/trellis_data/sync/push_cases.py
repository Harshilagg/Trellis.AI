"""Use case: push tagged cases to the shared store; keep restricted ones on this computer."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import StoredCase
from trellis_data.ports import CaseRepository, SharedCaseRepository


@dataclass(frozen=True)
class PushPlan:
    """What a push would do. Making a plan writes nothing."""

    create: list[StoredCase]
    update: list[StoredCase]
    unchanged: int
    restricted: list[StoredCase]  # saved locally, never uploaded
    remote_only: list[str]  # in the shared store but not here; never deleted
    seen: Mapping[str, str]
    documents: Mapping[str, Mapping[str, Mapping[str, Any]]]  # collection -> id -> data

    @property
    def max_writes(self) -> int:
        """Upper bound: an update may also save the old version. Counters are extra."""
        extra = sum(len(d) for d in self.documents.values())
        return len(self.create) + 2 * len(self.update) + extra


class PushCases:
    """Plan first, then apply exactly that plan."""

    def __init__(self, shared: SharedCaseRepository, restricted: CaseRepository) -> None:
        self._shared = shared
        self._restricted = restricted

    def plan(
        self,
        cases: Sequence[StoredCase],
        documents: Mapping[str, Mapping[str, Mapping[str, Any]]],
    ) -> PushPlan:
        """Compare the cases with what is stored (reads only)."""
        seen = self._shared.record_hashes()
        open_cases = [c for c in cases if not c.tags.restricted]
        leaked = [c.id for c in cases if c.tags.restricted and c.id in seen]
        if leaked:
            raise StorageError(f"restricted cases found in the shared store: {', '.join(leaked)}")
        changed = [c for c in open_cases if seen.get(c.id) != c.record_hash]
        return PushPlan(
            create=[c for c in changed if c.id not in seen],
            update=[c for c in changed if c.id in seen],
            unchanged=len(open_cases) - len(changed),
            restricted=[c for c in cases if c.tags.restricted],
            remote_only=sorted(set(seen) - {c.id for c in cases}),
            seen=seen,
            documents=documents,
        )

    def apply(self, plan: PushPlan) -> None:
        """Write the plan. Stopping halfway is safe: run the push again to finish."""
        local = self._restricted.record_hashes()
        new = [c for c in plan.restricted if local.get(c.id) != c.record_hash]
        if new:
            self._restricted.upsert_many(new, local)
        for collection, documents in plan.documents.items():
            self._shared.put_documents(collection, documents)
        self._shared.upsert_many([*plan.create, *plan.update], plan.seen)
