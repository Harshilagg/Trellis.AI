"""Reads human labels from CSV: case_id, target, [repeat], passed."""

from __future__ import annotations

import csv
from pathlib import Path

from trellis_evals.domain.errors import ConfigError
from trellis_evals.domain.models import HumanLabel

TRUE_VALUES = frozenset({"1", "true", "yes", "pass", "passed", "y"})
FALSE_VALUES = frozenset({"0", "false", "no", "fail", "failed", "n"})
REQUIRED_COLUMNS = ("case_id", "target", "passed")


class CsvLabelSource:
    """LabelSource for a CSV file with a header row."""

    def load(self, ref: str) -> list[HumanLabel]:
        """Parse labels; raise ConfigError naming the first bad row."""
        path = Path(ref)
        if not path.is_file():
            raise ConfigError(f"labels file not found: {ref}")
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise ConfigError(f"{ref}: missing columns {missing}")
            return [_parse_row(row, line) for line, row in enumerate(reader, start=2)]


def _parse_row(row: dict[str, str], line: int) -> HumanLabel:
    verdict = row["passed"].strip().casefold()
    if verdict not in TRUE_VALUES | FALSE_VALUES:
        raise ConfigError(f"line {line}: 'passed' must be true/false, got {row['passed']!r}")
    return HumanLabel(
        case_id=row["case_id"].strip(),
        target=row["target"].strip(),
        repeat=int(row.get("repeat") or 0),
        passed=verdict in TRUE_VALUES,
    )
