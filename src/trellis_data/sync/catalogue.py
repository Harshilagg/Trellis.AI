"""Counts per task, and the gaps: every task in the taxonomy that has too few cases."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from trellis_data.domain.models import ReviewStatus
from trellis_data.domain.tags import Pool, StoredCase, Taxonomy, not_scorable


@dataclass(frozen=True)
class CatalogueRow:
    """One task of the taxonomy."""

    sector: str
    subsector: str
    task: str
    status: str  # active | later
    cases: int
    drafts: int
    scorable: int  # not a draft, rejected, reference or for sale
    public: int
    restricted: int


def catalogue(cases: Sequence[StoredCase], taxonomy: Taxonomy) -> list[CatalogueRow]:
    """One row per task, including those with no cases."""
    counts: Counter[tuple[str, str, str, str]] = Counter()
    for c in cases:
        t = c.tags
        where = (t.sector, t.subsector, t.task)
        counts[(*where, "cases")] += 1
        counts[(*where, "public")] += t.pool is Pool.PUBLIC
        counts[(*where, "restricted")] += t.restricted
        counts[(*where, "drafts")] += t.review_status is ReviewStatus.DRAFT
        counts[(*where, "scorable")] += not_scorable(t) is None
    return [
        CatalogueRow(
            sector=sector.sector,
            subsector=name,
            task=task,
            status=sub.status,
            cases=counts[(sector.sector, name, task, "cases")],
            drafts=counts[(sector.sector, name, task, "drafts")],
            scorable=counts[(sector.sector, name, task, "scorable")],
            public=counts[(sector.sector, name, task, "public")],
            restricted=counts[(sector.sector, name, task, "restricted")],
        )
        for sector in taxonomy.sectors.values()
        for name, sub in sector.subsectors.items()
        for task in sub.tasks
    ]
