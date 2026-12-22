"""SQLite-backed Cache for judge verdicts, keyed by content hash."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from trellis_evals.domain.models import GradeResult

_SCHEMA = "CREATE TABLE IF NOT EXISTS grade_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)"


class SqliteCache:
    """Persistent key/value cache; safe to share across runs."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.execute(_SCHEMA)
        self._conn.commit()

    def get(self, key: str) -> GradeResult | None:
        """Return the cached GradeResult or None."""
        row = self._conn.execute("SELECT value FROM grade_cache WHERE key = ?", (key,)).fetchone()
        return GradeResult.model_validate_json(row[0]) if row else None

    def put(self, key: str, value: GradeResult) -> None:
        """Insert or replace the value for key."""
        self._conn.execute(
            "INSERT OR REPLACE INTO grade_cache (key, value) VALUES (?, ?)",
            (key, value.model_dump_json()),
        )
        self._conn.commit()

    def close(self) -> None:
        """Close the underlying connection."""
        self._conn.close()
