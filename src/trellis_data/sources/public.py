"""Public-dataset import: which datasets, at which pinned revision, and what came out."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pydantic import Field

from trellis_core.domain.cases import Frozen


class PublicDatasetSpec(Frozen):
    """One entry of config/public_datasets.yaml."""

    key: str = Field(min_length=1)
    catalogue_name: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    revision: str = Field(min_length=7)
    files: list[str] = Field(min_length=1)
    mapper: str = Field(min_length=1)
    citation: str = ""
    filter: dict[str, list[str]] = Field(default_factory=dict)

    @property
    def url(self) -> str:
        """Dataset page on the Hugging Face Hub."""
        return f"https://huggingface.co/datasets/{self.repo}"


class PublicImportConfig(Frozen):
    """The whole config file."""

    seed: int
    rows_per_dataset: int = Field(gt=0)
    datasets: list[PublicDatasetSpec]


class ImportStatus(StrEnum):
    """Outcome for one dataset."""

    IMPORTED = "imported"
    REFUSED = "refused"  # licence gate
    SKIPPED = "skipped"  # access / download / mapping failure


@dataclass(frozen=True)
class ImportResult:
    """Summary row for one dataset."""

    key: str
    status: ImportStatus
    licence: str = ""
    share_alike: bool = False
    eligible: int = 0
    sampled: int = 0
    detail: str = ""
