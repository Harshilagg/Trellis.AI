"""JSONL persistence for sections and draft cases under data/interim/<domain>/."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from trellis_core.domain.cases import Frozen, TestCase
from trellis_data.domain.errors import DraftError
from trellis_data.domain.models import DraftCase, Section
from trellis_data.domain.tags import StoredCase

M = TypeVar("M", bound=BaseModel)
MAX_REPORTED = 25


def write_jsonl(path: Path, records: Iterable[BaseModel]) -> None:
    """Write models as JSON lines (UTF-8, non-ASCII kept), atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for record in records:
            data = record.model_dump(mode="json", exclude_none=True)
            handle.write(json.dumps(data, ensure_ascii=False) + "\n")
    tmp.replace(path)


def read_jsonl(path: Path, model: type[M]) -> list[M]:
    """Read JSON lines into models; errors name the file and line."""
    items: list[M] = []
    errors: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                items.append(model.model_validate_json(line))
            except ValidationError as exc:
                details = "; ".join(
                    f"{'.'.join(map(str, e['loc'])) or 'record'}: {e['msg']}" for e in exc.errors()
                )
                errors.append(f"{path.name}:{number}: {details}")
    if errors:
        shown = "\n  ".join(errors[:MAX_REPORTED])
        more = (
            f"\n  ... and {len(errors) - MAX_REPORTED} more" if len(errors) > MAX_REPORTED else ""
        )
        raise DraftError(f"{len(errors)} invalid record(s):\n  {shown}{more}")
    return items


class CheckedOut(Frozen):
    """A stored case being edited, with the version the edit started from."""

    base: str  # record hash
    case: DraftCase


def write_checkout(path: Path, cases: Sequence[StoredCase]) -> None:
    """Write cases for editing, readable only by you."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    write_jsonl(path, [CheckedOut(base=c.record_hash, case=c.case) for c in cases])
    path.chmod(0o600)


def read_checkout(path: Path) -> list[CheckedOut]:
    """Read an edited file back."""
    if not path.is_file():
        raise DraftError(f"no such file: {path}")
    return read_jsonl(path, CheckedOut)


class JsonlSectionStore:
    """Sections at <interim>/<domain>/sections/<doc_id>.sections.jsonl."""

    def __init__(self, interim: Path) -> None:
        self._interim = interim

    def _dir(self, domain: str) -> Path:
        return self._interim / domain / "sections"

    def save(self, domain: str, doc_id: str, sections: Sequence[Section]) -> None:
        """Replace one document's sections."""
        write_jsonl(self._dir(domain) / f"{doc_id}.sections.jsonl", sections)

    def load(self, domain: str) -> list[Section]:
        """All sections of the domain, ordered by file name."""
        sections: list[Section] = []
        for path in sorted(self._dir(domain).glob("*.sections.jsonl")):
            sections.extend(read_jsonl(path, Section))
        return sections


class JsonlPublicCaseStore:
    """PublicCaseStore writing <root>/<key>.jsonl (root is usually data/interim/public)."""

    def __init__(self, root: Path, display_root: Path | None = None) -> None:
        self._root = root
        self._display_root = display_root

    def save(self, key: str, cases: Sequence[TestCase]) -> str:
        """Write the cases and return the file path (relative to display_root if given)."""
        path = self._root / f"{key}.jsonl"
        write_jsonl(path, cases)
        if self._display_root is not None and path.is_relative_to(self._display_root):
            return str(path.relative_to(self._display_root))
        return str(path)

    def load(self, key: str) -> list[TestCase]:
        """Read one dataset's cases back."""
        return read_jsonl(self._root / f"{key}.jsonl", TestCase)
