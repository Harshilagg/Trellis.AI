"""IFEval: verifiable instructions, mapped to code graders where possible, else the judge."""

from __future__ import annotations

from trellis_core.ifeval import MAPPERS, ifeval_graders
from trellis_evals.adapters.importers._common import (
    DatasetSource,
    Row,
    SamplingImporter,
    hf_rows,
)
from trellis_evals.domain.enums import Category
from trellis_evals.domain.models import TestCase

SOURCE = DatasetSource(
    hf_id="google/IFEval",
    license="Apache-2.0",
    citation="Zhou et al. 2023, Instruction-Following Evaluation",
)


def to_case(row: Row) -> TestCase | None:
    """Code graders for known instruction ids; one judge rubric covers the rest."""
    graders = ifeval_graders(row["instruction_id_list"], row["kwargs"])
    return TestCase(
        id=f"ifeval-{row['key']}",
        category=Category.INSTRUCTION_FOLLOWING,
        input=row["prompt"],
        graders=graders,
        metadata={
            **SOURCE.metadata(str(row["key"])),
            "instructions": ",".join(row["instruction_id_list"]),
        },
    )


def build() -> SamplingImporter:
    """Importer reading the train split (the only one)."""
    return SamplingImporter("ifeval", hf_rows(SOURCE.hf_id, None, "train"), to_case)


__all__ = ["MAPPERS", "build", "to_case"]
