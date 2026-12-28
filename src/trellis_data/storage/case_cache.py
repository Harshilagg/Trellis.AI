"""Local copy of the shared cases (SQLite), keyed by case id and content hash."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from contextlib import closing
from pathlib import Path

from trellis_data.domain.tags import StoredCase
from trellis_data.packs.shared_pack import PackManifest

SCHEMA = """
CREATE TABLE IF NOT EXISTS versions (
    id TEXT, content_hash TEXT, body TEXT NOT NULL, PRIMARY KEY (id, content_hash)
);
CREATE TABLE IF NOT EXISTS current (
    id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, sector TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    sector TEXT, task TEXT, changes INTEGER NOT NULL, newest TEXT, PRIMARY KEY (sector, task)
);
CREATE TABLE IF NOT EXISTS packs (
    name TEXT, version INTEGER, body TEXT NOT NULL, PRIMARY KEY (name, version)
);
"""


class CaseCache:
    """Readable only by you. Safe to delete: the next command downloads everything again."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._path = folder / "cases.sqlite"
        self._path.touch(mode=0o600)
        with closing(self._open()) as db, db:
            db.executescript(SCHEMA)

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=30)

    def tasks(self, sector: str) -> dict[str, tuple[int, str | None]]:
        """Task -> (change count, newest save time) at the last sync."""
        with closing(self._open()) as db:
            rows = db.execute("SELECT task, changes, newest FROM tasks WHERE sector=?", (sector,))
            return {task: (changes, newest) for task, changes, newest in rows}

    def save_task(
        self,
        sector: str,
        task: str,
        changes: int,
        newest: str | None,
        cases: Sequence[StoredCase],
    ) -> None:
        """Store a task's changed cases together with how far it is synced."""
        with closing(self._open()) as db, db:
            for c in cases:
                self._put(db, c)
                row = (c.id, c.content_hash, c.tags.sector)
                db.execute("INSERT OR REPLACE INTO current VALUES (?,?,?)", row)
            db.execute(
                "INSERT OR REPLACE INTO tasks VALUES (?,?,?,?)", (sector, task, changes, newest)
            )

    @staticmethod
    def _put(db: sqlite3.Connection, case: StoredCase) -> None:
        row = (case.id, case.content_hash, case.model_dump_json())
        db.execute("INSERT OR REPLACE INTO versions VALUES (?,?,?)", row)

    def cases(self, sector: str | None = None) -> list[StoredCase]:
        """Current cases, ordered by id."""
        query = "SELECT body FROM current JOIN versions USING (id, content_hash)"
        with closing(self._open()) as db:
            rows = db.execute(
                f"{query} WHERE ?1 IS NULL OR sector=?1 ORDER BY id",
                (sector,),
            ).fetchall()
        return [StoredCase.model_validate_json(body) for (body,) in rows]

    def version(self, case_id: str, content_hash: str) -> StoredCase | None:
        """One version of a case, if it was ever downloaded."""
        with closing(self._open()) as db:
            row = db.execute(
                "SELECT body FROM versions WHERE id=? AND content_hash=?", (case_id, content_hash)
            ).fetchone()
        return StoredCase.model_validate_json(row[0]) if row else None

    def add_versions(self, cases: Iterable[StoredCase]) -> None:
        """Keep old versions (needed by older packs)."""
        with closing(self._open()) as db, db:
            for case in cases:
                self._put(db, case)

    def pack(self, name: str, version: int) -> PackManifest | None:
        """A pack manifest, if it was downloaded."""
        with closing(self._open()) as db:
            row = db.execute(
                "SELECT body FROM packs WHERE name=? AND version=?", (name, version)
            ).fetchone()
        return PackManifest.model_validate_json(row[0]) if row else None

    def save_pack(self, manifest: PackManifest) -> None:
        """Keep a pack manifest."""
        with closing(self._open()) as db, db:
            row = (manifest.name, manifest.version, manifest.model_dump_json())
            db.execute("INSERT OR REPLACE INTO packs VALUES (?,?,?)", row)

    def clear(self) -> None:
        """Forget which cases are current and synced (old versions are kept)."""
        with closing(self._open()) as db, db:
            db.execute("DELETE FROM current")
            db.execute("DELETE FROM tasks")
