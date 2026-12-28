"""Append-only JSONL store for cross-check answers and grades (data/cache/crosscheck/)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from trellis_data.quality.crosscheck import AnswerRecord, GradeRecord

R = TypeVar("R", AnswerRecord, GradeRecord)
ANSWERS = "answers.jsonl"
GRADES = "grades.jsonl"


def _latest(path: Path, model: type[R]) -> dict[tuple[str, str], R]:
    """Last record per (case_id, model); a torn final line from a killed run is ignored."""
    latest: dict[tuple[str, str], R] = {}
    if not path.is_file():
        return latest
    for line in path.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = model.model_validate_json(line)
        except ValidationError:
            continue
        latest[(record.case_id, record.model)] = record
    return latest


def _append(path: Path, record: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n")
        handle.flush()


class JsonlCrossCheckStore:
    """CrossCheckStore under <root>/<domain>/ (root is usually data/cache/crosscheck)."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def answers(self, domain: str) -> dict[tuple[str, str], AnswerRecord]:
        """Latest answer per (case, model)."""
        return _latest(self._root / domain / ANSWERS, AnswerRecord)

    def grades(self, domain: str) -> dict[tuple[str, str], GradeRecord]:
        """Latest grade per (case, model)."""
        return _latest(self._root / domain / GRADES, GradeRecord)

    def add_answer(self, domain: str, record: AnswerRecord) -> None:
        """Append one answer."""
        _append(self._root / domain / ANSWERS, record)

    def add_grade(self, domain: str, record: GradeRecord) -> None:
        """Append one grade."""
        _append(self._root / domain / GRADES, record)
