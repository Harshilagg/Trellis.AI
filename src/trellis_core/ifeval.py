"""IFEval instruction ids mapped to code graders (shared by the evals and data importers)."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from trellis_core.domain.cases import GraderSpec
from trellis_core.importing import judge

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


def ifeval_graders(
    instruction_ids: Sequence[str], kwargs_list: Sequence[dict[str, Any] | None]
) -> list[GraderSpec]:
    """Code graders for known instruction ids; one judge rubric covers the rest."""
    graders: list[GraderSpec] = []
    unmapped: list[str] = []
    for instruction, raw_kwargs in zip(instruction_ids, kwargs_list, strict=True):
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
    return graders
