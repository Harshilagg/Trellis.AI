"""ValidatePack use case: load a pack and build every grader, collecting all problems."""

from __future__ import annotations

from dataclasses import dataclass, field

from trellis_evals.application.case_executor import PreparedCase
from trellis_evals.domain.errors import PackValidationError, TrellisError
from trellis_evals.domain.models import TestPack
from trellis_evals.domain.ports import GraderFactory, PackRepository


@dataclass(frozen=True)
class ValidationReport:
    """Outcome of validating a pack: the pack (if parseable) and any problems found."""

    pack: TestPack | None
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True if the pack parsed and every grader spec is valid."""
        return self.pack is not None and not self.problems


class ValidatePack:
    """Checks a pack can be run: schema, unique ids, known grader types and valid params."""

    def __init__(self, packs: PackRepository, build_grader: GraderFactory) -> None:
        self._packs = packs
        self._build_grader = build_grader

    def execute(self, ref: str) -> ValidationReport:
        """Validate without running anything."""
        try:
            pack = self._packs.load(ref)
        except PackValidationError as exc:
            return ValidationReport(pack=None, problems=[str(exc)])
        problems: list[str] = []
        for case in pack.cases:
            for spec in case.graders:
                try:
                    self._build_grader(spec)
                except TrellisError as exc:
                    problems.append(f"{case.id}: {exc}")
        return ValidationReport(pack=pack, problems=problems)

    def prepare(self, ref: str) -> tuple[TestPack, list[PreparedCase]]:
        """Load the pack and build graders, raising PackValidationError on any problem."""
        report = self.execute(ref)
        if report.pack is None or report.problems:
            raise PackValidationError("; ".join(report.problems[:20]))
        prepared = [
            PreparedCase(case=c, graders=[(s, self._build_grader(s)) for s in c.graders])
            for c in report.pack.cases
        ]
        return report.pack, prepared
