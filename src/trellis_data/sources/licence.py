"""Source registry: which catalogued datasets may be used, and how."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from trellis_core.domain.cases import Frozen
from trellis_data.domain.errors import LicenceRefusedError


class LicenceStatus(StrEnum):
    """How a catalogued dataset may be used in Trellis packs."""

    ALLOWED = "allowed"
    SHARE_ALIKE = "share_alike"  # only in a separate share-alike pack
    REFUSED = "refused"


_STATUS_BY_COMMERCIAL_USE = {
    "yes": LicenceStatus.ALLOWED,
    "yes, share-alike": LicenceStatus.SHARE_ALIKE,
}


def licence_status(commercial_use: str) -> LicenceStatus:
    """Map the catalogue's 'Commercial use' cell to a status. Anything unknown is refused."""
    return _STATUS_BY_COMMERCIAL_USE.get(commercial_use.strip().lower(), LicenceStatus.REFUSED)


class PublicDataset(Frozen):
    """One row of the catalogue's 'Public datasets' sheet."""

    name: str = Field(min_length=1)
    domain: str = ""
    commercial_use: str = ""
    licence: str = ""
    what_it_tests: str = ""
    access: str = ""
    size: str = ""
    languages: str = ""
    link: str = ""
    notes: str = ""

    @property
    def status(self) -> LicenceStatus:
        """Usage status derived from the 'Commercial use' column."""
        return licence_status(self.commercial_use)

    @property
    def attribution(self) -> str:
        """Attribution string stored on every case drawn from this dataset."""
        return f"{self.name} ({self.licence}) {self.link}".strip()


class DocumentSource(Frozen):
    """One row of the catalogue's document-sources sheet (e.g. 'India sources')."""

    source: str = Field(min_length=1)
    publisher: str = ""
    holds: str = ""
    use: str = ""
    reuse_terms: str = ""
    link: str = ""


class Registry(Frozen):
    """All catalogued sources, with licence gating."""

    datasets: list[PublicDataset]
    documents: list[DocumentSource] = Field(default_factory=list)

    def by_status(self, status: LicenceStatus) -> list[PublicDataset]:
        """Datasets with the given status, in catalogue order."""
        return [d for d in self.datasets if d.status is status]

    def get(self, name: str) -> PublicDataset:
        """Look a dataset up by its catalogue name (case-insensitive)."""
        for dataset in self.datasets:
            if dataset.name.lower() == name.lower():
                return dataset
        raise LicenceRefusedError(f"{name!r} is not in the catalogue, so it cannot be used")

    def require_usable(self, name: str, *, allow_share_alike: bool = False) -> PublicDataset:
        """Return the dataset if its licence permits use, else raise LicenceRefusedError."""
        dataset = self.get(name)
        if dataset.status is LicenceStatus.ALLOWED:
            return dataset
        if dataset.status is LicenceStatus.SHARE_ALIKE and allow_share_alike:
            return dataset
        raise LicenceRefusedError(
            f"{dataset.name}: commercial use is {dataset.commercial_use!r} "
            f"({dataset.licence}); refused"
        )
