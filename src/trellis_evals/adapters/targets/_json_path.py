"""Minimal JSONPath subset: `$.a.b[0].c` / `a.b[0]`. Enough to pick an answer from a response."""

from __future__ import annotations

import re
from typing import Any

from trellis_evals.domain.errors import TargetError

_TOKEN = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def parse_path(path: str) -> list[str | int]:
    """Split a dotted/indexed path into keys (str) and list indexes (int)."""
    trimmed = path.removeprefix("$").lstrip(".")
    steps: list[str | int] = []
    for key, index in _TOKEN.findall(trimmed):
        steps.append(int(index) if index else key)
    return steps


def extract(data: Any, path: str) -> Any:
    """Return the value at path, raising TargetError if it is missing."""
    current = data
    for step in parse_path(path):
        try:
            current = current[step]
        except (KeyError, IndexError, TypeError):
            raise TargetError(f"response has no value at path '{path}'") from None
    return current
