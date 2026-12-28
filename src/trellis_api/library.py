"""Trellis' own cases for client runs: read only, and never confidential ones."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence

from trellis_app.domain.errors import Invalid, Unavailable
from trellis_app.domain.models import CatalogueRow, TrellisChoice
from trellis_core.domain.cases import TestCase
from trellis_core.domain.errors import TrellisError
from trellis_data.domain.tags import StoredCase, Taxonomy, not_scorable
from trellis_data.packs.packing import to_test_case


def runnable(case: StoredCase) -> bool:
    """Reviewed, for scoring, not for sale, and not from a confidential source."""
    return not_scorable(case.tags) is None and not case.tags.restricted


class TrellisLibrary:
    """CaseLibrary over the shared case store."""

    def __init__(
        self, taxonomy: Callable[[], Taxonomy], cases: Callable[[], Sequence[StoredCase]]
    ) -> None:
        self._taxonomy = taxonomy
        self._cases = cases
        self._lock = threading.Lock()  # the store and its cache are used by one thread at a time

    def _runnable(self) -> list[StoredCase]:
        with self._lock:
            try:
                return [c for c in self._cases() if runnable(c)]
            except TrellisError as exc:
                raise Unavailable(f"Trellis' cases can't be read now: {exc}") from exc

    def catalogue(self) -> list[CatalogueRow]:
        """See the port."""
        homes = [(c.tags.sector, c.tags.subsector, c.tags.task) for c in self._runnable()]
        return [
            CatalogueRow(
                sector=sector.sector, subsector=name, task=task, status=sub.status,
                cases=homes.count((sector.sector, name, task)),
            )
            for sector in self._taxonomy().sectors.values()
            for name, sub in sector.subsectors.items()
            for task in sub.tasks
        ]  # fmt: skip

    def choose(self, choices: Sequence[TrellisChoice]) -> list[TestCase]:
        """See the port."""
        sectors = self._taxonomy().sectors
        for c in choices:
            sub = (
                sectors[c.sector].subsectors.get(c.subsector or "") if c.sector in sectors else None
            )
            if (
                c.sector not in sectors
                or (c.subsector and sub is None)
                or (c.task and (sub is None or c.task not in sub.tasks))
            ):
                where = ".".join(p for p in (c.sector, c.subsector, c.task) if p)
                raise Invalid(f"the Trellis catalogue has no {where}")
        return [_tagged(c) for c in self._runnable() if any(_fits(c, choice) for choice in choices)]


def _fits(case: StoredCase, choice: TrellisChoice) -> bool:
    t = case.tags
    return (
        t.sector == choice.sector
        and choice.subsector in (None, t.subsector)
        and choice.task in (None, t.task)
    )


def _tagged(case: StoredCase) -> TestCase:
    """The runnable case, with its place in the catalogue for the breakdowns."""
    found = to_test_case(case.case)
    where = {"origin": "trellis", "subsector": case.tags.subsector, "task": case.tags.task}
    return found.model_copy(update={"metadata": {**found.metadata, **where}})
