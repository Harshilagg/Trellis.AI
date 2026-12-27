"""Use case: produce draft cases with the configured CaseDrafter and store them."""

from __future__ import annotations

from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DraftCase
from trellis_data.domain.ports import CaseDrafter, CaseStore, DomainConfigLoader, SectionStore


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

    def execute(self, domain: str) -> list[DraftCase]:
        """Draft the domain's cases and store them."""
        config = self._configs.load(domain)
        drafted = self._drafter.draft(config, self._sections.load(domain))
        wrong = [
            c.id for c in drafted if c.domain != domain or c.category not in config.weights.topics
        ]
        if wrong:
            raise DraftError(f"cases with unknown domain or topic: {wrong[:10]}")
        self._cases.save(domain, drafted)
        return drafted
