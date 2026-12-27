"""Use case: structural checks on drafts (draft-check)."""

from __future__ import annotations

from dataclasses import dataclass

from trellis_data.domain.ports import CaseStore, DomainConfigLoader
from trellis_data.domain.verification import Issue, Severity, check_structure


@dataclass(frozen=True)
class CheckReport:
    """Result of draft-check."""

    cases: int
    judge_cases: int
    issues: list[Issue]

    @property
    def ok(self) -> bool:
        """True if there are no errors."""
        return not any(i.severity is Severity.ERROR for i in self.issues)


class CheckDrafts:
    """Load drafts and run structure checks (grader names are injected from outside)."""

    def __init__(
        self, configs: DomainConfigLoader, cases: CaseStore, grader_names: frozenset[str] | None
    ) -> None:
        self._configs = configs
        self._cases = cases
        self._grader_names = grader_names

    def execute(self, domain: str) -> CheckReport:
        """Check the domain's stored drafts."""
        config = self._configs.load(domain)
        cases = self._cases.load(domain)
        issues = check_structure(cases, config, self._grader_names)
        return CheckReport(len(cases), sum(c.uses_judge for c in cases), issues)
