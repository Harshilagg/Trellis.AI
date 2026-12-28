"""ReviewSheet as a CSV file (opens in any spreadsheet; UTF-8 with BOM for Excel)."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

from trellis_data.quality.crosscheck import ReviewRow

FIXED_HEAD = ["case_id", "topic", "question", "expected_answer", "quote", "source"]
FIXED_TAIL = ["flags", "my_decision", "my_note"]
ANSWER_PREFIX = "answer_"
FLAG_SEPARATOR = ";"


class CsvReviewSheet:
    """data/review/review.csv."""

    def __init__(self, path: Path, display_root: Path | None = None) -> None:
        self._path = path
        self._display_root = display_root

    def read(self) -> list[ReviewRow]:
        """Existing rows; answers are not read back (they are regenerated)."""
        if not self._path.is_file():
            return []
        with self._path.open(encoding="utf-8-sig", newline="") as handle:
            return [
                ReviewRow(
                    case_id=row.get("case_id", ""),
                    topic=row.get("topic", ""),
                    question=row.get("question", ""),
                    expected_answer=row.get("expected_answer", ""),
                    quote=row.get("quote", ""),
                    answers={},
                    flags=[f for f in row.get("flags", "").split(FLAG_SEPARATOR) if f],
                    my_decision=(row.get("my_decision") or "").strip(),
                    my_note=(row.get("my_note") or "").strip(),
                )
                for row in csv.DictReader(handle)
            ]

    def write(self, rows: Sequence[ReviewRow], models: Sequence[str]) -> str:
        """Write all rows atomically; return the path."""
        columns = [*FIXED_HEAD, *(ANSWER_PREFIX + m for m in models), *FIXED_TAIL]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".csv.tmp")
        with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow(
                    {
                        "case_id": row.case_id,
                        "topic": row.topic,
                        "question": row.question,
                        "expected_answer": row.expected_answer,
                        "quote": row.quote,
                        "source": row.source,
                        **{ANSWER_PREFIX + m: row.answers.get(m, "") for m in models},
                        "flags": FLAG_SEPARATOR.join(row.flags),
                        "my_decision": row.my_decision,
                        "my_note": row.my_note,
                    }
                )
        tmp.replace(self._path)
        if self._display_root is not None and self._path.is_relative_to(self._display_root):
            return str(self._path.relative_to(self._display_root))
        return str(self._path)
