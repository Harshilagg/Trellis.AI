"""Use case: extract every document of a domain into sections and store them."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_data.domain.errors import DataError
from trellis_data.domain.ports import DocumentExtractor, DomainConfigLoader, SectionStore


@dataclass(frozen=True)
class DocumentResult:
    """Outcome of ingesting one document."""

    doc_id: str
    sections: int
    characters: int
    error: str | None = None


class IngestDocuments:
    """Extract -> store, per document; one failing document does not stop the others."""

    def __init__(
        self, configs: DomainConfigLoader, extractor: DocumentExtractor, store: SectionStore
    ) -> None:
        self._configs = configs
        self._extractor = extractor
        self._store = store

    def execute(self, domain: str, only: set[str] | None = None) -> list[DocumentResult]:
        """Ingest the domain's documents (or only the given doc_ids)."""
        config = self._configs.load(domain)
        results: list[DocumentResult] = []
        for spec in config.documents:
            if only and spec.doc_id not in only:
                continue
            try:
                sections = self._extractor.extract(spec)
            except DataError as exc:
                results.append(DocumentResult(spec.doc_id, 0, 0, str(exc)))
                continue
            self._store.save(domain, spec.doc_id, sections)
            chars = sum(len(s.text) for s in sections)
            results.append(DocumentResult(spec.doc_id, len(sections), chars))
        return results
