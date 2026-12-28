"""Use case: import licence-cleared public datasets at pinned revisions (import-public)."""

from __future__ import annotations

from collections.abc import Collection

from trellis_core.domain.cases import Provenance
from trellis_core.domain.errors import DatasetImportError
from trellis_data.domain.errors import LicenceRefusedError
from trellis_data.ports import (
    CatalogueReader,
    PublicCaseStore,
    PublicConfigLoader,
    PublicSourceFactory,
)
from trellis_data.sources.licence import LicenceStatus
from trellis_data.sources.public import ImportResult, ImportStatus


class ImportPublic:
    """Gate each configured dataset by the catalogue, sample it, store it, report per dataset.

    A refused licence or a failed download skips that dataset only; the rest still import.
    """

    def __init__(
        self,
        catalogue: CatalogueReader,
        config: PublicConfigLoader,
        sources: PublicSourceFactory,
        store: PublicCaseStore,
    ) -> None:
        self._catalogue = catalogue
        self._config = config
        self._sources = sources
        self._store = store

    def execute(self, only: Collection[str] | None = None) -> list[ImportResult]:
        """Import every configured dataset (or only the given keys)."""
        registry = self._catalogue.read()
        config = self._config.load()
        results: list[ImportResult] = []
        for spec in config.datasets:
            if only and spec.key not in only:
                continue
            try:
                entry = registry.require_usable(spec.catalogue_name, allow_share_alike=True)
            except LicenceRefusedError as exc:
                results.append(ImportResult(spec.key, ImportStatus.REFUSED, detail=str(exc)))
                continue
            share_alike = entry.status is LicenceStatus.SHARE_ALIKE
            provenance = Provenance(
                source=spec.repo,
                source_url=spec.url,
                revision=spec.revision,
                licence=entry.licence,
                attribution=f"{spec.citation}. {entry.name} ({entry.licence}), {spec.url}",
                share_alike=share_alike,
            )
            source = self._sources(spec, provenance)
            try:
                cases = source.sample(config.rows_per_dataset, config.seed)
            except DatasetImportError as exc:
                results.append(
                    ImportResult(
                        spec.key, ImportStatus.SKIPPED, entry.licence, share_alike, detail=str(exc)
                    )
                )
                continue
            where = self._store.save(spec.key, cases)
            results.append(
                ImportResult(
                    spec.key,
                    ImportStatus.IMPORTED,
                    entry.licence,
                    share_alike,
                    eligible=source.eligible,
                    sampled=len(cases),
                    detail=where,
                )
            )
        return results
