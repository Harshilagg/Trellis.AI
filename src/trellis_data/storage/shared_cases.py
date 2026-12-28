"""CaseStore over the shared cases: what cross-check, review and pack building work on."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from trellis_data.domain.errors import StorageError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.domain.tags import Origin, StoredCase, not_scorable, with_case
from trellis_data.ports import SharedCaseRepository


class SharedCases:
    """Our own cases of one sector (domain). Imported datasets are left out."""

    def __init__(self, repository: SharedCaseRepository, scoring_only: bool = False) -> None:
        """scoring_only: leave out reference, for-sale and rejected cases."""
        self._repository = repository
        self._scoring_only = scoring_only
        self._loaded: dict[str, dict[str, StoredCase]] = {}

    def load(self, domain: str) -> list[DraftCase]:
        """The domain's cases, ordered by id."""
        cases = [c for c in self._repository.query(domain) if c.tags.origin is Origin.TRELLIS]
        if self._scoring_only:
            cases = [c for c in cases if not_scorable(c.tags) is None]
        self._loaded[domain] = {c.id: c for c in cases}
        return [c.case for c in cases]

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:
        """Save the cases that changed since load(). Refused if someone else changed them too."""
        before = self._loaded.get(domain, {})
        unknown = [c.id for c in cases if c.id not in before]
        if unknown:
            raise StorageError(f"new cases need a home; use `trellis data push`: {unknown[:10]}")
        edited = [with_case(before[c.id], c) for c in cases if c != before[c.id].case]
        if edited:
            seen = {i: c.record_hash for i, c in before.items()}
            self._repository.upsert_many(edited, seen)
            self._repository.write_summaries()
            before.update({c.id: c for c in edited})


class Drafts:
    """The drafts of some subsectors: checked and reviewed before they may be scored."""

    def __init__(self, repository: SharedCaseRepository, subsectors: Collection[str]) -> None:
        self._repository = repository
        self._subsectors = frozenset(subsectors)

    def load(self, domain: str) -> list[DraftCase]:
        """The chosen drafts, ordered by id."""
        return [
            c.case
            for c in self._repository.query(domain)
            if c.tags.review_status is ReviewStatus.DRAFT and c.tags.subsector in self._subsectors
        ]

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:
        """Not supported."""
        raise StorageError("drafts are only read here; save them with review-import or checkin")


class MemoryCases:
    """A fixed list of cases, to check changes before they are saved."""

    def __init__(self, cases: Sequence[DraftCase]) -> None:
        self._cases = list(cases)

    def load(self, domain: str) -> list[DraftCase]:
        """The domain's cases."""
        return [c for c in self._cases if c.domain == domain]

    def save(self, domain: str, cases: Sequence[DraftCase]) -> None:
        """Not supported."""
        raise StorageError("these cases are only being checked")
