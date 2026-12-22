"""IFEval: verifiable instructions, mapped to code graders where possible, else the judge."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from trellis_evals.adapters.importers._common import (
    DatasetSource,
    Row,
    SamplingImporter,
    hf_rows,
    judge,
)
from trellis_evals.domain.enums import Category
from trellis_evals.domain.models import GraderSpec, TestCase

SOURCE = DatasetSource(
    hf_id="google/IFEval",
    license="Apache-2.0",
    citation="Zhou et al. 2023, Instruction-Following Evaluation",
)

Mapper = Callable[[dict[str, Any]], GraderSpec | None]


def _words(kw: dict[str, Any]) -> GraderSpec | None:
    count = int(kw["num_words"])
    if kw.get("relation") == "less than":
        return GraderSpec(type="max_words", params={"limit": max(1, count - 1)})
    return GraderSpec(type="regex_match", params={"pattern": rf"(?:\S+\s+){{{count - 1}}}\S+"})


MAPPERS: dict[str, Mapper] = {
    "punctuation:no_comma": lambda kw: GraderSpec(type="regex_absent", params={"pattern": ","}),
    "length_constraints:number_words": _words,
    "change_case:english_lowercase": lambda kw: GraderSpec(
        type="regex_absent", params={"pattern": "[A-Z]", "ignore_case": False}
    ),
    "change_case:english_capital": lambda kw: GraderSpec(
        type="regex_absent", params={"pattern": "[a-z]", "ignore_case": False}
    ),
    "keywords:existence": lambda kw: GraderSpec(
        type="contains_all", params={"values": list(kw["keywords"])}
    ),
    "keywords:forbidden_words": lambda kw: GraderSpec(
        type="not_contains", params={"values": list(kw["forbidden_words"])}
    ),
    "detectable_format:json_format": lambda kw: GraderSpec(type="json_valid"),
    "startend:end_checker": lambda kw: GraderSpec(
        type="regex_match", params={"pattern": re.escape(kw["end_phrase"]) + r"\W*$"}
    ),
    "startend:quotation": lambda kw: GraderSpec(
        type="regex_match", params={"pattern": r'(?s)^\s*".*"\s*$'}
    ),
    "detectable_content:postscript": lambda kw: GraderSpec(
        type="contains_all", params={"values": [kw["postscript_marker"]]}
    ),
}


def to_case(row: Row) -> TestCase | None:
    """Code graders for known instruction ids; one judge rubric covers the rest."""
    graders: list[GraderSpec] = []
    unmapped: list[str] = []
    for instruction, raw_kwargs in zip(row["instruction_id_list"], row["kwargs"], strict=True):
        kwargs = {k: v for k, v in (raw_kwargs or {}).items() if v is not None}
        mapper = MAPPERS.get(instruction)
        spec = mapper(kwargs) if mapper else None
        if spec is None:
            unmapped.append(f"{instruction} {kwargs}" if kwargs else instruction)
        else:
            graders.append(spec)
    if unmapped:
        graders.append(
            judge(
                "Pass only if the response follows these instructions from the "
                "prompt: " + "; ".join(unmapped)
            )
        )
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
