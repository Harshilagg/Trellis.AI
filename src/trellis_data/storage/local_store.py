"""CaseRepository in one JSONL file: the restricted store, offline work and tests."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from trellis_data.domain.errors import ConflictError
from trellis_data.domain.tags import StoredCase
from trellis_data.storage.jsonl_store import read_jsonl, write_jsonl


class LocalJsonStore:
    """Cases in <folder>/cases.jsonl, readable only by you."""

    def __init__(self, folder: Path) -> None:
        self._path = folder / "cases.jsonl"

    def _load(self) -> dict[str, StoredCase]:
        if not self._path.is_file():
            return {}
        return {c.id: c for c in read_jsonl(self._path, StoredCase)}

    def get(self, ids: Collection[str]) -> dict[str, StoredCase]:
        """The cases that exist among these ids."""
        found = self._load()
        return {i: found[i] for i in ids if i in found}

    def query(self, sector: str | None = None, pool: str | None = None) -> list[StoredCase]:
        """Cases matching every given filter, ordered by id."""
        return [
            c
            for _, c in sorted(self._load().items())
            if (sector is None or c.tags.sector == sector)
            and (pool is None or c.tags.pool.value == pool)
        ]

    def record_hashes(self) -> dict[str, str]:
        """Case id -> record hash."""
        return {i: c.record_hash for i, c in self._load().items()}

    def upsert_many(self, cases: Sequence[StoredCase], seen: Mapping[str, str]) -> None:
        """Save all cases, or none if one changed since `seen` (see the port)."""
        stored = self._load()
        for case in cases:
            now = stored[case.id].record_hash if case.id in stored else None
            if now != seen.get(case.id):
                raise ConflictError(f"{case.id} changed since it was read; read it again")
        stored.update({c.id: c for c in cases})
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        write_jsonl(self._path, [c for _, c in sorted(stored.items())])
        self._path.chmod(0o600)
