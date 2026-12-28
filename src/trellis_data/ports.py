"""Ports (Protocols) the application layer depends on. Adapters implement them."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any, Protocol

from trellis_core.domain.cases import Message, Provenance, TestCase
from trellis_core.guard.llm_models import ModelsFile
from trellis_data.domain.models import DocumentSpec, DomainConfig, DraftCase, Section
from trellis_data.domain.tags import StoredCase
from trellis_data.quality.crosscheck import AnswerRecord, GradeRecord, ReviewRow
from trellis_data.quality.verification import CaseGrader as CaseGrader
from trellis_data.quality.verification import VerificationReport
from trellis_data.sources.licence import Registry
from trellis_data.sources.public import PublicDatasetSpec, PublicImportConfig


class CatalogueReader(Protocol):
    """Reads the source catalogue (datasets + document sources) into a Registry."""

    def read(self) -> Registry:
        """Return every catalogued source."""
        ...


class DomainConfigLoader(Protocol):
    """Loads config/domains/<domain>/ into a DomainConfig."""

    def load(self, domain: str) -> DomainConfig:
        """Return the named domain's config."""
        ...


class DocumentExtractor(Protocol):
    """Turns one source document into sections."""

    def extract(self, spec: DocumentSpec) -> list[Section]:
        """Read the document and split it according to spec.split."""
        ...


class SectionStore(Protocol):
    """Persists ingested sections per domain and document."""

    def save(self, domain: str, doc_id: str, sections: Sequence[Section]) -> None:
        """Replace the stored sections of one document."""
        ...

    def load(self, domain: str) -> list[Section]:
        """All stored sections of a domain."""
        ...


class CaseDrafter(Protocol):
    """Produces draft cases from sections. Swapping drafters is the only change needed to
    move from hand-written cases to model-drafted ones."""

    def draft(self, domain: DomainConfig, sections: Sequence[Section]) -> list[DraftCase]:
        """Return draft cases for the domain."""
        ...


class CaseStore(Protocol):
    """Persists draft cases."""

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:
        """Replace the domain's stored drafts."""
        ...

    def load(self, domain: str) -> list[DraftCase]:
        """The domain's stored drafts."""
        ...


class ChatModel(Protocol):
    """A chat model (used by LLMDrafter and cross-checking)."""

    @property
    def name(self) -> str:
        """Model identifier."""
        ...

    async def complete(self, messages: Sequence[Message]) -> str:
        """Return the model's reply text."""
        ...


class PublicDatasetSource(Protocol):
    """Samples cases from one licence-cleared public dataset."""

    @property
    def catalogue_name(self) -> str:
        """The dataset's Name in the catalogue (used for licence gating)."""
        ...

    def sample(self, n: int, seed: int) -> list[TestCase]:
        """Return n deterministic samples."""
        ...

    @property
    def eligible(self) -> int:
        """How many rows mapped to cases in the last sample() call."""
        ...


class PublicSourceFactory(Protocol):
    """Builds the source for one configured dataset, stamping the given provenance."""

    def __call__(self, spec: PublicDatasetSpec, provenance: Provenance) -> PublicDatasetSource:
        """Return the dataset's source."""
        ...


class PublicConfigLoader(Protocol):
    """Reads config/public_datasets.yaml."""

    def load(self) -> PublicImportConfig:
        """Return the import config."""
        ...


class PublicCaseStore(Protocol):
    """Persists imported public cases, one file per dataset."""

    def save(self, key: str, cases: Sequence[TestCase]) -> str:
        """Write the dataset's cases; return where they went."""
        ...


class ReportWriter(Protocol):
    """Persists a verification report (e.g. as Markdown + JSON)."""

    def write(self, report: VerificationReport) -> None:
        """Write the report."""
        ...


class ModelsConfigLoader(Protocol):
    """Reads config/models.yaml."""

    def load(self) -> ModelsFile:
        """Return the model config."""
        ...


class CrossCheckStore(Protocol):
    """Append-only store of cross-check answers and grades (what makes resume work)."""

    def answers(self, domain: str) -> dict[tuple[str, str], AnswerRecord]:
        """Latest answer per (case_id, model)."""
        ...

    def grades(self, domain: str) -> dict[tuple[str, str], GradeRecord]:
        """Latest grade per (case_id, model)."""
        ...

    def add_answer(self, domain: str, record: AnswerRecord) -> None:
        """Persist one answer immediately."""
        ...

    def add_grade(self, domain: str, record: GradeRecord) -> None:
        """Persist one grade immediately."""
        ...


class ReviewSheet(Protocol):
    """The human review round trip (data/review/review.csv)."""

    def read(self) -> list[ReviewRow]:
        """Existing rows (empty if there is no sheet yet)."""
        ...

    def write(self, rows: Sequence[ReviewRow], models: Sequence[str]) -> str:
        """Write the sheet; return where it went."""
        ...


class CaseRepository(Protocol):
    """Tagged cases, addressed one by one (unlike CaseStore, which replaces a whole domain)."""

    def get(self, ids: Collection[str]) -> dict[str, StoredCase]:
        """The cases that exist among these ids."""
        ...

    def query(self, sector: str | None = None, pool: str | None = None) -> list[StoredCase]:
        """Cases matching every given filter, ordered by id."""
        ...

    def record_hashes(self) -> dict[str, str]:
        """Case id -> record hash of everything stored."""
        ...

    def upsert_many(self, cases: Sequence[StoredCase], seen: Mapping[str, str]) -> None:
        """Save cases. `seen` holds the record hash you last read for each id (no entry = new);
        raises ConflictError if a stored case no longer matches it."""
        ...


class SharedCaseRepository(CaseRepository, Protocol):
    """A CaseRepository the team shares; it also holds the taxonomy and source details."""

    def put_documents(self, collection: str, documents: Mapping[str, Mapping[str, Any]]) -> None:
        """Replace small reference documents."""
        ...

    def write_summaries(self) -> None:
        """Recount the summaries kept beside the cases."""
        ...

    def flat_cases(self) -> list[StoredCase]:
        """Cases still in the first layout, cases/{case_id}."""
        ...

    def copy_flat(self) -> None:
        """Copy cases of the first layout, with their revisions, into their task folders."""
        ...

    def delete_flat(self) -> None:
        """Delete the first layout, but only cases whose copy is identical."""
        ...
