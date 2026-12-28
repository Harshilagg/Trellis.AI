"""Use case: move cases from the first Firestore layout into taxonomy folders."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_data.domain.tags import StoredCase
from trellis_data.ports import SharedCaseRepository


@dataclass(frozen=True)
class MigrationPlan:
    """What the migration would move."""

    flat: list[StoredCase]
    already_moved: int
    after: list[StoredCase]  # everything stored once the migration is done


class MigrateLayout:
    """Copy, verify, then delete. Safe to run again if it stops halfway."""

    def __init__(self, store: SharedCaseRepository) -> None:
        self._store = store

    def plan(self) -> MigrationPlan:
        """Read both layouts; writes nothing."""
        flat, moved = self._store.flat_cases(), self._store.query()
        after = {c.id: c for c in [*flat, *moved]}
        return MigrationPlan(flat, len(moved), list(after.values()))

    def apply(self) -> None:
        """Do it. `delete_flat` refuses unless every copy reads back identical."""
        self._store.copy_flat()
        self._store.write_summaries()
        self._store.delete_flat()
