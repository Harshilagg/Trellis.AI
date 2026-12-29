"""Trellis' public sample cases. The only Trellis cases the app can reach.

The full sector packs are a private test pool: anyone who could run them would read them in the
results. So this reads the sample files in packs/, and never the shared case store.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path

import yaml

from trellis_app.domain.errors import Invalid, Unavailable
from trellis_app.domain.models import CatalogueRow, TrellisChoice
from trellis_core.domain.cases import TestCase

SECTOR = "bfsi"
SAMPLE = "bfsi_india_v0_public_sample"


class SampleLibrary:
    """CaseLibrary over the public sample pack."""

    def __init__(self, packs: Path) -> None:
        self._packs = packs

    @cached_property
    def _cases(self) -> list[TestCase]:
        try:
            places = yaml.safe_load((self._packs / f"{SAMPLE}.places.yaml").read_text("utf-8"))
            lines = (self._packs / f"{SAMPLE}.jsonl").read_text("utf-8").splitlines()
            return [_placed(TestCase.model_validate_json(x), places) for x in lines if x.strip()]
        except (OSError, ValueError, KeyError) as exc:
            raise Unavailable(
                f"the sample pack can't be read ({type(exc).__name__}): start it from its "
                "own folder"
            ) from exc

    def catalogue(self) -> list[CatalogueRow]:
        """See the port."""
        found = Counter((c.metadata["subsector"], c.metadata["task"]) for c in self._cases)
        return [
            CatalogueRow(sector=SECTOR, subsector=sub, task=task, status="active", cases=n)
            for (sub, task), n in sorted(found.items())
        ]

    def choose(self, choices: Sequence[TrellisChoice]) -> list[TestCase]:
        """See the port."""
        chosen: set[str] = set()
        for choice in choices:
            fits = [c.id for c in self._cases if _fits(c, choice)]
            if not fits:
                where = ".".join(p for p in (choice.sector, choice.subsector, choice.task) if p)
                raise Invalid(f"the sample pack has no {where}")
            chosen.update(fits)
        return [c for c in self._cases if c.id in chosen]


def _fits(case: TestCase, choice: TrellisChoice) -> bool:
    return (
        choice.sector == SECTOR
        and choice.subsector in (None, case.metadata["subsector"])
        and choice.task in (None, case.metadata["task"])
    )


def _placed(case: TestCase, places: dict[str, str]) -> TestCase:
    """The case with its place in the taxonomy, for the breakdowns."""
    subsector, task = places[case.id].split(".")
    if case.metadata.get("public_sample_eligible") is not True:
        raise ValueError("not a public case")
    where = {"origin": "trellis", "subsector": subsector, "task": task}
    return case.model_copy(update={"metadata": {**case.metadata, **where}})
