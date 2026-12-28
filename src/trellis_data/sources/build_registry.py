"""Use case: read the catalogue and summarise what may be used."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_data.ports import CatalogueReader
from trellis_data.sources.licence import LicenceStatus, PublicDataset, Registry


@dataclass(frozen=True)
class RegistrySummary:
    """Datasets grouped by licence status, plus document-source count."""

    registry: Registry
    allowed: list[PublicDataset]
    share_alike: list[PublicDataset]
    refused: list[PublicDataset]


class BuildRegistry:
    """Load the catalogue and group datasets by licence status."""

    def __init__(self, catalogue: CatalogueReader) -> None:
        self._catalogue = catalogue

    def execute(self) -> RegistrySummary:
        """Read the catalogue and return the grouped summary."""
        registry = self._catalogue.read()
        return RegistrySummary(
            registry=registry,
            allowed=registry.by_status(LicenceStatus.ALLOWED),
            share_alike=registry.by_status(LicenceStatus.SHARE_ALIKE),
            refused=registry.by_status(LicenceStatus.REFUSED),
        )
