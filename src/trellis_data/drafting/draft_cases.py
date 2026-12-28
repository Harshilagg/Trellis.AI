"""Use case: produce draft cases with the configured CaseDrafter and store them."""

from __future__ import annotations

from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.ports import CaseDrafter, CaseStore, DomainConfigLoader, SectionStore


class DraftCases:
    """Load sections -> draft -> check domain/topic labels -> store."""

    def __init__(
        self,
        configs: DomainConfigLoader,
        sections: SectionStore,
        drafter: CaseDrafter,
        cases: CaseStore,
    ) -> None:
        self._configs = configs
        self._sections = sections
        self._drafter = drafter
        self._cases = cases

    def has_reviewed(self, domain: str) -> bool:
        """True once human review decisions are stored (re-drafting would erase them)."""
        return any(c.review_status is not ReviewStatus.UNREVIEWED for c in self._cases.load(domain))

    def execute(self, domain: str) -> list[DraftCase]:
        """Draft the domain's cases and store them. Refuses to overwrite reviewed cases."""
        if self.has_reviewed(domain):
            raise DraftError(
                f"{domain} has reviewed cases; re-drafting would erase the review decisions"
            )
        config = self._configs.load(domain)
        drafted = self._drafter.draft(config, self._sections.load(domain))
        wrong = [
            c.id for c in drafted if c.domain != domain or c.category not in config.weights.topics
        ]
        if wrong:
            raise DraftError(f"cases with unknown domain or topic: {wrong[:10]}")
        self._cases.save(domain, drafted)
        return drafted
