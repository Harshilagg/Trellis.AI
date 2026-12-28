"""PublicDatasetSource backed by pinned HF files and a mapper."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from trellis_core.domain.cases import Provenance, TestCase
from trellis_core.domain.errors import DatasetImportError
from trellis_core.importing import Row
from trellis_data.sources.adapters.hf.files import pinned_rows
from trellis_data.sources.adapters.hf.mappers import MAPPERS
from trellis_data.sources.public import PublicDatasetSpec


def _keep(row: Row, filters: dict[str, list[str]]) -> bool:
    return all(str(row.get(field)) in allowed for field, allowed in filters.items())


class HfPublicSource:
    """Loads, filters, maps and samples one dataset; provenance goes on every case."""

    def __init__(self, spec: PublicDatasetSpec, provenance: Provenance, cache_dir: Path) -> None:
        if spec.mapper not in MAPPERS:
            raise DatasetImportError(f"{spec.key}: unknown mapper {spec.mapper!r}")
        self._spec = spec
        self._provenance = provenance
        self._cache_dir = cache_dir
        self.eligible = 0

    @property
    def catalogue_name(self) -> str:
        """Catalogue row this source is gated by."""
        return self._spec.catalogue_name

    def _meta(self, source_id: str) -> dict[str, Any]:
        provenance = self._provenance.model_copy(update={"source_id": source_id})
        return {
            **provenance.as_metadata(),
            "dataset": self._spec.key,
            "citation": self._spec.citation,
        }

    def sample(self, n: int, seed: int) -> list[TestCase]:
        """Seeded sample of n mapped cases, sorted by id."""
        mapper = MAPPERS[self._spec.mapper]
        rows = [r for r in pinned_rows(self._spec, self._cache_dir) if _keep(r, self._spec.filter)]
        by_id: dict[str, TestCase] = {}
        for row in rows:
            case = mapper(row, self._meta)
            if case is not None:
                by_id.setdefault(case.id, case)
        cases = sorted(by_id.values(), key=lambda c: c.id)
        self.eligible = len(cases)
        if not cases:
            raise DatasetImportError(f"{self._spec.key}: no rows could be mapped")
        picked = random.Random(seed).sample(cases, k=min(n, len(cases)))
        return sorted(picked, key=lambda c: c.id)
