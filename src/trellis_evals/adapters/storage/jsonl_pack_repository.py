"""Loads/saves test packs as JSONL files: one TestCase per line, pack name = file stem."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from trellis_evals.domain.errors import PackValidationError
from trellis_evals.domain.models import TestCase, TestPack


class JsonlPackRepository:
    """PackRepository backed by local .jsonl files."""

    def load(self, ref: str) -> TestPack:
        """Parse every line; collect all problems with line numbers before failing."""
        path = Path(ref)
        if not path.is_file():
            raise PackValidationError(f"pack not found: {ref}")
        cases: list[TestCase] = []
        problems: list[str] = []
        with path.open(encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    cases.append(TestCase.model_validate(json.loads(line)))
                except (json.JSONDecodeError, ValidationError) as exc:
                    problems.append(f"line {line_no}: {_short(exc)}")
        if problems:
            raise PackValidationError(f"{ref}: " + "; ".join(problems[:20]))
        try:
            return TestPack(name=path.stem, cases=cases)
        except ValidationError as exc:
            raise PackValidationError(f"{ref}: {_short(exc)}") from exc

    def save(self, pack: TestPack, ref: str) -> None:
        """Write the pack as UTF-8 JSONL (non-ASCII kept readable)."""
        path = Path(ref)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [case.model_dump_json(exclude_none=True) for case in pack.cases]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _short(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'case'}: {e['msg']}" for e in exc.errors()[:3]
        )
    return str(exc)
