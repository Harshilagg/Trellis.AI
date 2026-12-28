"""ImportDataset use case: sample a public dataset into a validated, runnable pack."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from trellis_core.domain.errors import DatasetImportError, TrellisError
from trellis_core.domain.results import TestPack
from trellis_core.ports.evaluation import DatasetImporter, GraderFactory, PackRepository


@dataclass(frozen=True)
class ImportOutcome:
    """Where the pack was written and how many cases it has."""

    ref: str
    cases: int


class ImportDataset:
    """Samples N cases, checks every grader spec builds, then saves the pack."""

    def __init__(
        self,
        resolve_importer: Callable[[str], DatasetImporter],
        packs: PackRepository,
        build_grader: GraderFactory,
    ) -> None:
        self._resolve_importer = resolve_importer
        self._packs = packs
        self._build_grader = build_grader

    def execute(
        self, dataset: str, n: int, seed: int, out_ref: str, pack_name: str
    ) -> ImportOutcome:
        """Import and save; raises DatasetImportError if a mapped case is not runnable."""
        cases = self._resolve_importer(dataset).sample(n, seed)
        for case in cases:
            for spec in case.graders:
                try:
                    self._build_grader(spec)
                except TrellisError as exc:
                    raise DatasetImportError(f"{dataset} mapped an invalid grader: {exc}") from exc
        self._packs.save(TestPack(name=pack_name, cases=cases), out_ref)
        return ImportOutcome(ref=out_ref, cases=len(cases))
