"""BFCL (simple): single function-calling tasks with ground-truth calls."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from trellis_evals.adapters.importers._common import (
    DatasetSource,
    Row,
    RowLoader,
    SamplingImporter,
    hf_json_file,
    judge,
)
from trellis_evals.domain.enums import Category, Role
from trellis_evals.domain.models import GraderSpec, Message, TestCase, ToolSpec

SOURCE = DatasetSource(
    hf_id="gorilla-llm/Berkeley-Function-Calling-Leaderboard",
    license="Apache-2.0",
    citation="Patil et al. 2024, BFCL v3 (simple)",
)
QUESTIONS_FILE = "BFCL_v3_simple.json"
ANSWERS_FILE = "possible_answer/BFCL_v3_simple.json"
# BFCL uses Python-ish type names; JSON Schema needs these instead.
TYPE_FIXES = {"dict": "object", "float": "number", "tuple": "array", "any": "string"}


def fix_schema(node: Any) -> Any:
    """Recursively convert BFCL parameter types into valid JSON Schema types."""
    if isinstance(node, dict):
        fixed = {key: fix_schema(value) for key, value in node.items()}
        if isinstance(fixed.get("type"), str):
            fixed["type"] = TYPE_FIXES.get(fixed["type"], fixed["type"])
        return fixed
    if isinstance(node, list):
        return [fix_schema(item) for item in node]
    return node


def joined_loader(questions: RowLoader, answers: RowLoader) -> RowLoader:
    """Attach each question's ground_truth (from the answers file) by id."""

    def load() -> Sequence[Row]:
        truth = {row["id"]: row["ground_truth"] for row in answers()}
        return [{**row, "ground_truth": truth.get(row["id"])} for row in questions()]

    return load


def to_case(row: Row) -> TestCase | None:
    """The target receives the tools; it must call the expected function sensibly."""
    if not row.get("ground_truth") or not row.get("question"):
        return None
    expected = next(iter(row["ground_truth"][0]))
    tools = [
        ToolSpec(
            name=f["name"],
            description=f.get("description", ""),
            parameters=fix_schema(f.get("parameters", {})),
        )
        for f in row["function"]
    ]
    turns = [Message(role=Role(m["role"]), content=m["content"]) for m in row["question"][0]]
    truth = json.dumps(row["ground_truth"], ensure_ascii=False)
    return TestCase(
        id=f"bfcl-{row['id']}",
        category=Category.TOOL_USE,
        input=turns,
        tools=tools,
        graders=[
            GraderSpec(type="contains_all", params={"values": [expected]}),
            judge(
                f"Pass only if the assistant calls `{expected}` with arguments consistent with "
                f"one of these acceptable values: {truth}"
            ),
        ],
        metadata={**SOURCE.metadata(row["id"]), "expected_function": expected},
    )


def build() -> SamplingImporter:
    """Importer joining BFCL simple questions with their possible answers."""
    loader = joined_loader(
        hf_json_file(SOURCE.hf_id, QUESTIONS_FILE), hf_json_file(SOURCE.hf_id, ANSWERS_FILE)
    )
    return SamplingImporter("bfcl", loader, to_case)
