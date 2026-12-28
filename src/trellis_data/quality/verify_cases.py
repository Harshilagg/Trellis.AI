"""Use case: verify cases against their sources and the target mix (verify)."""

from __future__ import annotations

from collections import Counter

from trellis_data.domain.models import ReviewStatus
from trellis_data.ports import (
    CaseGrader,
    CaseStore,
    DomainConfigLoader,
    ReportWriter,
    SectionStore,
)
from trellis_data.quality.verification import (
    Issue,
    Severity,
    VerificationReport,
    check_duplicates,
    check_mix,
    check_self_test,
    check_sources,
)


class VerifyCases:
    """Sources, duplicates, grader self-test and mix; the report goes to the ReportWriter."""

    def __init__(
        self,
        configs: DomainConfigLoader,
        sections: SectionStore,
        cases: CaseStore,
        writer: ReportWriter,
        grader: CaseGrader | None = None,
    ) -> None:
        self._configs = configs
        self._sections = sections
        self._cases = cases
        self._writer = writer
        self._grader = grader

    def execute(self, domain: str) -> VerificationReport:
        """Verify the domain's cases and write the report."""
        config = self._configs.load(domain)
        cases = self._cases.load(domain)
        sections = {(s.doc_id, s.section_id): s for s in self._sections.load(domain)}
        issues = check_sources(cases, config, sections) + check_duplicates(cases)
        if self._grader is not None:
            issues += check_self_test(cases, self._grader)
        elif cases:
            issues.append(
                Issue("*", "self_test", "no grader runner wired; self-test skipped", Severity.INFO)
            )
        if not cases:
            issues.append(Issue("*", "no_cases", f"there are no cases for {domain}"))
        reviewed = [c for c in cases if c.review_status is not ReviewStatus.DRAFT]
        mix, mix_issues = check_mix(reviewed, config)
        issues += mix_issues
        report = VerificationReport(
            domain=domain,
            cases=len(cases),
            issues=issues,
            mix=mix,
            by_check=dict(Counter(i.check for i in issues if i.severity is Severity.ERROR)),
            cited_documents=dict(Counter(c.source.doc_id for c in cases).most_common()),
        )
        self._writer.write(report)
        return report
