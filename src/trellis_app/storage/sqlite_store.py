"""The client store in one SQLite file, readable only by the user who runs Trellis.

Every query names the workspace. `secure_delete` overwrites deleted rows, and the default
rollback journal is removed after each change, so deleted answers don't stay behind in the folder.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from trellis_app.domain.client_cases import StoredClientCase
from trellis_app.domain.errors import Conflict, Invalid, NotFound
from trellis_app.domain.models import (
    AuditEvent,
    ClientPack,
    Deleted,
    Job,
    JobState,
    PackVersion,
    Report,
    Run,
    Target,
    Token,
    User,
    Workspace,
)
from trellis_app.domain.redaction import blank_answers, redact_result
from trellis_core.domain.cases import TestCase, TestPack
from trellis_core.domain.errors import ConfigError
from trellis_core.domain.reports import RunManifest
from trellis_core.domain.results import CaseResult

DAY = timedelta(hours=24)
M = TypeVar("M", bound=BaseModel)

VERSION = 1  # of the tables; kept in the file as PRAGMA user_version
BEFORE = "client.before-v1.sqlite"  # the file as it was before the tables changed

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tokens (
  hash TEXT PRIMARY KEY, id TEXT NOT NULL, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL,
  kind TEXT NOT NULL, expires_at TEXT, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS targets (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL, name TEXT NOT NULL,
  body TEXT NOT NULL, UNIQUE (workspace_id, name));
CREATE TABLE IF NOT EXISTS target_requests (
  target_id TEXT NOT NULL REFERENCES targets(id) ON DELETE CASCADE, workspace_id TEXT NOT NULL,
  user_id TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS target_requests_at ON target_requests (target_id, at);
CREATE TABLE IF NOT EXISTS packs (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL, name TEXT NOT NULL,
  body TEXT NOT NULL, UNIQUE (workspace_id, name));
CREATE TABLE IF NOT EXISTS cases (
  pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE, workspace_id TEXT NOT NULL,
  user_id TEXT NOT NULL, case_id TEXT NOT NULL, body TEXT NOT NULL,
  PRIMARY KEY (pack_id, case_id));
CREATE TABLE IF NOT EXISTS pack_versions (
  pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE, workspace_id TEXT NOT NULL,
  user_id TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL, cases TEXT NOT NULL,
  PRIMARY KEY (pack_id, version));
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL,
  created_at TEXT NOT NULL, body TEXT NOT NULL, cases TEXT NOT NULL, manifest TEXT);
CREATE TABLE IF NOT EXISTS results (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, workspace_id TEXT NOT NULL,
  user_id TEXT NOT NULL, case_id TEXT NOT NULL, subject TEXT NOT NULL, repeat INTEGER NOT NULL,
  at TEXT NOT NULL, expired INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL,
  PRIMARY KEY (run_id, case_id, subject, repeat));
CREATE TABLE IF NOT EXISTS jobs (
  run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE, workspace_id TEXT NOT NULL,
  user_id TEXT NOT NULL, state TEXT NOT NULL, resume_at TEXT, created_at TEXT NOT NULL,
  worker TEXT, beat TEXT, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS workers (id TEXT PRIMARY KEY, seen_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL,
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, body TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
  n INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT NOT NULL, user_id TEXT NOT NULL,
  body TEXT NOT NULL);
"""

# Tables that had org_id, and whether their body repeats it.
OLD_TABLES = {
    "tokens": True, "targets": True, "target_requests": False, "packs": True, "cases": False,
    "pack_versions": True, "runs": True, "results": False, "jobs": True, "reports": True,
    "audit": True,
}  # fmt: skip


def _upgrade(db: sqlite3.Connection) -> None:
    """From the tables with organisations and passwords to workspaces and users."""
    db.execute("ALTER TABLE orgs RENAME TO workspaces")
    db.execute("ALTER TABLE users RENAME COLUMN org_id TO workspace_id")
    db.execute(
        "UPDATE users SET body = json_set(json_remove(body, '$.org_id', '$.password_hash'), "
        "'$.workspace_id', workspace_id)"
    )
    db.execute("DELETE FROM tokens WHERE kind = 'session'")
    for table, in_body in OLD_TABLES.items():
        db.execute(f"ALTER TABLE {table} RENAME COLUMN org_id TO workspace_id")
        db.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")
        db.execute(
            f"UPDATE {table} SET user_id = COALESCE((SELECT id FROM users "
            f"WHERE users.workspace_id = {table}.workspace_id ORDER BY rowid LIMIT 1), '')"
        )
        if in_body:
            db.execute(
                f"UPDATE {table} SET body = json_set(json_remove(body, '$.org_id'), "
                "'$.workspace_id', workspace_id, '$.user_id', user_id)"
            )


def _t(when: datetime | None) -> str | None:
    """Times are compared as text, so they must all look the same."""
    return None if when is None else when.isoformat(timespec="microseconds")


def _cases_json(cases: Sequence[TestCase]) -> str:
    return json.dumps([c.model_dump(mode="json") for c in cases], ensure_ascii=False)


class SqliteClientStore:
    """ClientStore. Opens a connection per call, so threads and processes can share the file."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(folder, 0o700)
        self._path = folder / "client.sqlite"
        self._before = folder / BEFORE
        self._path.touch(mode=0o600)
        os.chmod(self._path, 0o600)
        with self._tx() as db:  # the API and the worker may start together: one of them upgrades
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise ConfigError("this data was written by a newer version; update the app first")
            if (
                version == 0
                and db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'orgs'"
                ).fetchone()
            ):
                self._keep_copy()
                _upgrade(db)
            for statement in SCHEMA.split(";"):
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {VERSION}")

    def _keep_copy(self) -> None:
        """The file as it is now. Retention and "delete all data" remove it too."""
        self._before.unlink(missing_ok=True)
        self._before.touch(mode=0o600)
        with self._open() as now, closing(sqlite3.connect(self._before)) as copy:
            now.backup(copy)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=15, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")
            yield db
        finally:
            db.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        """All or nothing, and one writer at a time."""
        with self._open() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")

    def _all(self, sql: str, *args: Any) -> list[sqlite3.Row]:
        with self._open() as db:
            return db.execute(sql, args).fetchall()

    def _bodies(self, model: type[M], sql: str, *args: Any) -> list[M]:
        return [model.model_validate_json(r["body"]) for r in self._all(sql, *args)]

    def _one(self, model: type[M], what: str, sql: str, *args: Any) -> M:
        found = self._bodies(model, sql, *args)
        if not found:
            raise NotFound(f"no such {what}")
        return found[0]

    # ------------------------------------------------------------ accounts

    def save_workspace(self, workspace: Workspace) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "INSERT OR REPLACE INTO workspaces VALUES (?, ?)",
                (workspace.id, workspace.model_dump_json()),
            )

    def workspace(self, workspace_id: str) -> Workspace:
        """See the port."""
        return self._one(
            Workspace, "workspace", "SELECT body FROM workspaces WHERE id = ?", workspace_id
        )

    def allowed_providers(self, workspace_id: str) -> frozenset[str]:
        """See the port."""
        return self.workspace(workspace_id).settings.allowed_providers

    def workspaces(self) -> list[Workspace]:
        """See the port."""
        return self._bodies(Workspace, "SELECT body FROM workspaces ORDER BY id")

    def first_start(self, workspace: Workspace, user: User) -> None:
        """See the port."""
        with self._tx() as db:
            if db.execute("SELECT 1 FROM users").fetchone():
                return
            space = (workspace.id, workspace.model_dump_json())
            db.execute("INSERT INTO workspaces VALUES (?, ?)", space)
            person = (user.id, workspace.id, user.model_dump_json())
            db.execute("INSERT INTO users VALUES (?, ?, ?)", person)

    def users(self) -> list[User]:
        """See the port."""
        return self._bodies(User, "SELECT body FROM users ORDER BY rowid")

    def save_token(self, token: Token, token_hash: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "INSERT INTO tokens (hash, id, workspace_id, user_id, kind, expires_at, body) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (token_hash, token.id, token.workspace_id, token.user_id, token.kind,
                 _t(token.expires_at), token.model_dump_json()),
            )  # fmt: skip

    def token(self, token_hash: str, now: datetime) -> Token | None:
        """See the port."""
        found = self._bodies(
            Token,
            "SELECT body FROM tokens WHERE hash = ? AND (expires_at IS NULL OR expires_at > ?)",
            token_hash,
            _t(now),
        )
        return found[0] if found else None

    def tokens(self, workspace_id: str) -> list[Token]:
        """See the port."""
        sql = "SELECT body FROM tokens WHERE workspace_id = ? AND kind = 'api' ORDER BY rowid"
        return self._bodies(Token, sql, workspace_id)

    def delete_token(self, workspace_id: str, token_id: str) -> bool:
        """See the port."""
        with self._tx() as db:
            sql = "DELETE FROM tokens WHERE workspace_id = ? AND id = ?"
            return db.execute(sql, (workspace_id, token_id)).rowcount > 0

    # ------------------------------------------------------------ targets

    def save_target(self, target: Target) -> None:
        """See the port."""
        row = (target.id, target.workspace_id, target.user_id, target.name,
               target.model_dump_json())  # fmt: skip
        try:
            with self._tx() as db:
                db.execute(
                    "INSERT INTO targets (id, workspace_id, user_id, name, body) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET name = excluded.name, body = excluded.body "
                    "WHERE workspace_id = excluded.workspace_id",
                    row,
                )
        except sqlite3.IntegrityError:
            raise Conflict(f"there is already a target called {target.name!r}") from None

    def target(self, workspace_id: str, target_id: str) -> Target:
        """See the port."""
        sql = "SELECT body FROM targets WHERE workspace_id = ? AND id = ?"
        return self._one(Target, "target", sql, workspace_id, target_id)

    def targets(self, workspace_id: str) -> list[Target]:
        """See the port."""
        return self._bodies(
            Target, "SELECT body FROM targets WHERE workspace_id = ? ORDER BY name", workspace_id
        )

    def delete_target(self, workspace_id: str, target_id: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "DELETE FROM targets WHERE workspace_id = ? AND id = ?", (workspace_id, target_id)
            )

    def count_request(
        self, workspace_id: str, target_id: str, now: datetime, cap: int
    ) -> datetime | None:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM target_requests WHERE at <= ?", (_t(now - DAY),))
            sql = (
                "SELECT at FROM target_requests WHERE workspace_id = ? AND target_id = ? "
                "ORDER BY at"
            )
            times = [r["at"] for r in db.execute(sql, (workspace_id, target_id))]
            if len(times) >= cap:
                return datetime.fromisoformat(times[len(times) - cap]) + DAY
            db.execute(
                "INSERT INTO target_requests (target_id, workspace_id, user_id, at) "
                "SELECT id, workspace_id, user_id, ? FROM targets "
                "WHERE workspace_id = ? AND id = ?",
                (_t(now), workspace_id, target_id),
            )
        return None

    def requests_today(self, workspace_id: str, target_id: str, now: datetime) -> int:
        """See the port."""
        sql = (
            "SELECT COUNT(*) FROM target_requests "
            "WHERE workspace_id = ? AND target_id = ? AND at > ?"
        )
        return int(self._all(sql, workspace_id, target_id, _t(now - DAY))[0][0])

    # ------------------------------------------------------------ packs

    def save_pack(self, pack: ClientPack) -> None:
        """See the port."""
        try:
            with self._tx() as db:
                db.execute(
                    "INSERT INTO packs (id, workspace_id, user_id, name, body) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (pack.id, pack.workspace_id, pack.user_id, pack.name, pack.model_dump_json()),
                )
        except sqlite3.IntegrityError:
            raise Conflict(f"there is already a pack called {pack.name!r}") from None

    def save_checks(self, pack: ClientPack) -> None:
        """See the port."""
        with self._tx() as db:
            changed = db.execute(
                "UPDATE packs SET body = ? WHERE workspace_id = ? AND id = ?",
                (pack.model_dump_json(), pack.workspace_id, pack.id),
            )
            if changed.rowcount != 1:
                raise NotFound("no such pack")

    def packs(self, workspace_id: str) -> list[ClientPack]:
        """See the port."""
        return self._bodies(
            ClientPack, "SELECT body FROM packs WHERE workspace_id = ? ORDER BY name", workspace_id
        )

    def pack(self, workspace_id: str, pack_id: str) -> ClientPack:
        """See the port."""
        sql = "SELECT body FROM packs WHERE workspace_id = ? AND id = ?"
        return self._one(ClientPack, "pack", sql, workspace_id, pack_id)

    def delete_pack(self, workspace_id: str, pack_id: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "DELETE FROM packs WHERE workspace_id = ? AND id = ?", (workspace_id, pack_id)
            )

    def save_cases(
        self, workspace_id: str, pack_id: str, cases: Sequence[StoredClientCase]
    ) -> None:
        """See the port."""
        owner = self.pack(workspace_id, pack_id).user_id
        with self._tx() as db:
            db.executemany(
                "INSERT INTO cases (pack_id, workspace_id, user_id, case_id, body) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (pack_id, case_id) DO UPDATE SET body = excluded.body",
                [(pack_id, workspace_id, owner, c.case.id, c.model_dump_json()) for c in cases],
            )

    def cases(self, workspace_id: str, pack_id: str) -> list[StoredClientCase]:
        """See the port."""
        self.pack(workspace_id, pack_id)
        sql = "SELECT body FROM cases WHERE workspace_id = ? AND pack_id = ? ORDER BY rowid"
        return self._bodies(StoredClientCase, sql, workspace_id, pack_id)

    def save_version(self, version: PackVersion, cases: Sequence[TestCase]) -> None:
        """See the port."""
        row = (version.pack_id, version.workspace_id, version.user_id, version.version,
               version.model_dump_json(), _cases_json(cases))  # fmt: skip
        try:
            with self._tx() as db:
                db.execute(
                    "INSERT INTO pack_versions "
                    "(pack_id, workspace_id, user_id, version, body, cases) VALUES (?,?,?,?,?,?)",
                    row,
                )
        except sqlite3.IntegrityError:
            raise Conflict("the pack changed at the same moment; try again") from None

    def versions(self, workspace_id: str, pack_id: str) -> list[PackVersion]:
        """See the port."""
        self.pack(workspace_id, pack_id)
        sql = (
            "SELECT body FROM pack_versions WHERE workspace_id = ? AND pack_id = ? ORDER BY version"
        )
        return self._bodies(PackVersion, sql, workspace_id, pack_id)

    def version_cases(self, workspace_id: str, pack_id: str, version: int) -> list[TestCase]:
        """See the port."""
        sql = (
            "SELECT cases FROM pack_versions WHERE workspace_id = ? AND pack_id = ? AND version = ?"
        )
        rows = self._all(sql, workspace_id, pack_id, version)
        if not rows:
            raise NotFound(f"the pack has no version {version}")
        return [TestCase.model_validate(c) for c in json.loads(rows[0]["cases"])]

    # ------------------------------------------------------------ runs

    def save_run(self, run: Run, cases: TestPack, job: Job) -> None:
        """See the port."""
        with self._tx() as db:
            row = (run.id, run.workspace_id, run.user_id, _t(run.created_at),
                   run.model_dump_json(), _cases_json(cases.cases))  # fmt: skip
            db.execute(
                "INSERT INTO runs (id, workspace_id, user_id, created_at, body, cases) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                row,
            )
            queued = (run.id, run.workspace_id, job.user_id, job.state, _t(job.created_at),
                   job.model_dump_json())  # fmt: skip
            db.execute(
                "INSERT INTO jobs (run_id, workspace_id, user_id, state, created_at, body) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                queued,
            )

    def run(self, workspace_id: str, run_id: str) -> Run:
        """See the port."""
        return self._one(
            Run,
            "run",
            "SELECT body FROM runs WHERE workspace_id = ? AND id = ?",
            workspace_id,
            run_id,
        )

    def runs(self, workspace_id: str) -> list[Run]:
        """See the port."""
        sql = "SELECT body FROM runs WHERE workspace_id = ? ORDER BY created_at DESC, id"
        return self._bodies(Run, sql, workspace_id)

    def run_cases(self, workspace_id: str, run_id: str) -> TestPack:
        """See the port."""
        run = self.run(workspace_id, run_id)
        rows = self._all(
            "SELECT cases FROM runs WHERE workspace_id = ? AND id = ?", workspace_id, run_id
        )
        cases = [TestCase.model_validate(c) for c in json.loads(rows[0]["cases"])]
        return TestPack(name=run.pack_name, cases=cases)

    def save_manifest(self, workspace_id: str, manifest: RunManifest) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "UPDATE runs SET manifest = ? WHERE workspace_id = ? AND id = ?",
                (manifest.model_dump_json(), workspace_id, manifest.run_id),
            )

    def manifest(self, workspace_id: str, run_id: str) -> RunManifest | None:
        """See the port."""
        rows = self._all(
            "SELECT manifest FROM runs WHERE workspace_id = ? AND id = ?", workspace_id, run_id
        )
        if not rows:
            raise NotFound("no such run")
        return RunManifest.model_validate_json(rows[0][0]) if rows[0][0] else None

    def save_result(self, workspace_id: str, run_id: str, result: CaseResult) -> None:
        """See the port. Anything that looks like a key is removed first."""
        clean = redact_result(result)
        row = (clean.case_id, clean.target, clean.repeat, _t(clean.started_at),
               clean.model_dump_json(), workspace_id, run_id)  # fmt: skip
        with self._tx() as db:
            saved = db.execute(
                "INSERT OR REPLACE INTO results "
                "(run_id, workspace_id, user_id, case_id, subject, repeat, at, body) "
                "SELECT id, workspace_id, user_id, ?, ?, ?, ?, ? FROM runs "
                "WHERE workspace_id = ? AND id = ?",
                row,
            ).rowcount
        if not saved:  # deleted while the answer was on its way
            raise NotFound("the run was deleted")

    def results(self, workspace_id: str, run_id: str) -> list[CaseResult]:
        """See the port."""
        self.run(workspace_id, run_id)
        sql = (
            "SELECT body FROM results WHERE workspace_id = ? AND run_id = ? "
            "ORDER BY subject, case_id, repeat"
        )
        return self._bodies(CaseResult, sql, workspace_id, run_id)

    # ------------------------------------------------------------ jobs

    def job(self, workspace_id: str, run_id: str) -> Job:
        """See the port."""
        return self._one(
            Job,
            "run",
            "SELECT body FROM jobs WHERE workspace_id = ? AND run_id = ?",
            workspace_id,
            run_id,
        )

    def claim_job(self, worker: str, now: datetime, stale_before: datetime) -> Job | None:
        """See the port. A workspace with a live running job gets no second one."""
        with self._tx() as db:
            row = db.execute(
                "SELECT body FROM jobs AS j WHERE ("
                "  state = 'queued' OR (state = 'paused_for_quota' AND resume_at <= :now)"
                "  OR (state = 'running' AND (beat IS NULL OR beat < :stale))"
                ") AND NOT EXISTS (SELECT 1 FROM jobs AS o WHERE o.workspace_id = j.workspace_id"
                "  AND o.state = 'running' AND o.beat >= :stale)"
                " ORDER BY created_at LIMIT 1",
                {"now": _t(now), "stale": _t(stale_before)},
            ).fetchone()
            if row is None:
                return None
            job = Job.model_validate_json(row["body"])
            job = job.model_copy(
                update={"state": JobState.RUNNING, "message": "", "resume_at": None}
            )
            db.execute(
                "UPDATE jobs SET state = 'running', resume_at = NULL, worker = ?, beat = ?, "
                "body = ? WHERE run_id = ?",
                (worker, _t(now), job.model_dump_json(), job.run_id),
            )
        return job

    def heartbeat(self, worker: str, job: Job | None, now: datetime) -> bool:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM workers WHERE seen_at < ?", (_t(now - DAY),))
            db.execute("INSERT OR REPLACE INTO workers VALUES (?, ?)", (worker, _t(now)))
            if job is None:
                return True
            sql = "UPDATE jobs SET beat = ? WHERE run_id = ? AND worker = ? AND state = 'running'"
            return db.execute(sql, (_t(now), job.run_id, worker)).rowcount > 0

    def worker_seen(self) -> datetime | None:
        """See the port."""
        seen = self._all("SELECT MAX(seen_at) FROM workers")[0][0]
        return datetime.fromisoformat(seen) if seen else None

    def update_job(self, worker: str, job: Job) -> bool:
        """See the port."""
        with self._tx() as db:
            return (
                db.execute(
                    "UPDATE jobs SET state = ?, resume_at = ?, body = ? "
                    "WHERE run_id = ? AND worker = ? AND state = 'running'",
                    (job.state, _t(job.resume_at), job.model_dump_json(), job.run_id, worker),
                ).rowcount
                > 0
            )

    def change_state(
        self, workspace_id: str, run_id: str, allowed: set[JobState], job: Job
    ) -> bool:
        """See the port."""
        marks = ",".join("?" * len(allowed))
        with self._tx() as db:
            return (
                db.execute(
                    "UPDATE jobs SET state = ?, resume_at = ?, worker = NULL, body = ? "
                    f"WHERE workspace_id = ? AND run_id = ? AND state IN ({marks})",
                    (job.state, _t(job.resume_at), job.model_dump_json(), workspace_id, run_id,
                     *sorted(allowed)),
                ).rowcount
                > 0
            )  # fmt: skip

    # ------------------------------------------------------------ reports and audit

    def save_report(self, report: Report, content: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "INSERT INTO reports "
                "(id, workspace_id, user_id, run_id, created_at, body, content) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (report.id, report.workspace_id, report.user_id, report.run_id,
                 _t(report.created_at), report.model_dump_json(), content),
            )  # fmt: skip

    def reports(self, workspace_id: str) -> list[Report]:
        """See the port."""
        sql = "SELECT body FROM reports WHERE workspace_id = ? ORDER BY created_at DESC, id"
        return self._bodies(Report, sql, workspace_id)

    def report(self, workspace_id: str, report_id: str) -> tuple[Report, str]:
        """See the port."""
        sql = "SELECT body, content FROM reports WHERE workspace_id = ? AND id = ?"
        rows = self._all(sql, workspace_id, report_id)
        if not rows:
            raise NotFound("no such report")
        return Report.model_validate_json(rows[0]["body"]), rows[0]["content"]

    def add_audit(self, event: AuditEvent) -> None:
        """See the port."""
        with self._tx() as db:
            row = (event.workspace_id, event.user_id, event.model_dump_json())
            db.execute("INSERT INTO audit (workspace_id, user_id, body) VALUES (?, ?, ?)", row)

    def audit(self, workspace_id: str, limit: int) -> list[AuditEvent]:
        """See the port."""
        sql = "SELECT body FROM audit WHERE workspace_id = ? ORDER BY n DESC LIMIT ?"
        return self._bodies(AuditEvent, sql, workspace_id, limit)

    # ------------------------------------------------------------ deletion

    def expire_answers(self, workspace_id: str, before: datetime, note: str) -> int:
        """See the port."""
        if self._before.exists() and self._before.stat().st_mtime < before.timestamp():
            self._before.unlink(missing_ok=True)
        with self._tx() as db:
            rows = db.execute(
                "SELECT rowid, run_id, body FROM results "
                "WHERE workspace_id = ? AND at < ? AND expired = 0",
                (workspace_id, _t(before)),
            ).fetchall()
            for row in rows:
                blank = blank_answers(CaseResult.model_validate_json(row["body"]), note)
                db.execute(
                    "UPDATE results SET body = ?, expired = 1 WHERE rowid = ?",
                    (blank.model_dump_json(), row["rowid"]),
                )
            sql = "DELETE FROM reports WHERE workspace_id = ? AND created_at < ?"
            gone = db.execute(sql, (workspace_id, _t(before))).rowcount
            for run_id in {r["run_id"] for r in rows}:  # newer reports can quote these answers
                db.execute("DELETE FROM reports WHERE run_id = ?", (run_id,))
        if rows or gone:
            self._compact()
        return len(rows)

    def delete_workspace_data(self, workspace_id: str) -> Deleted:
        """See the port."""
        tables = {
            "answers": "results", "reports": "reports", "runs": "runs", "cases": "cases",
            "packs": "packs", "targets": "targets",
        }  # fmt: skip
        with self._tx() as db:
            counts = {
                name: db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE workspace_id = ?", (workspace_id,)
                ).fetchone()[0]
                for name, table in tables.items()
            }
            for table in (*tables.values(), "jobs", "pack_versions", "target_requests", "audit"):
                db.execute(f"DELETE FROM {table} WHERE workspace_id = ?", (workspace_id,))
        self._before.unlink(missing_ok=True)
        self._compact()
        return Deleted(**counts)

    def _compact(self) -> None:
        """Rewrite the file without the deleted pages."""
        try:
            with self._open() as db:
                db.execute("VACUUM")
        except sqlite3.OperationalError as exc:
            raise Invalid(f"deleted, but the file could not be compacted yet: {exc}") from exc
