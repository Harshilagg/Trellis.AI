"""The client store in one SQLite file, readable only by the user who runs Trellis.

Every query names the organisation. `secure_delete` overwrites deleted rows, and the default
rollback journal is removed after each change, so deleted answers don't stay behind in the folder.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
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
    Org,
    PackVersion,
    Report,
    Run,
    Target,
    Token,
    User,
)
from trellis_app.domain.redaction import blank_answers, redact_result
from trellis_core.domain.cases import TestCase, TestPack
from trellis_core.domain.reports import RunManifest
from trellis_core.domain.results import CaseResult

DAY = timedelta(hours=24)
M = TypeVar("M", bound=BaseModel)

SCHEMA = """
CREATE TABLE IF NOT EXISTS orgs (id TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, org_id TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tokens (
  hash TEXT PRIMARY KEY, id TEXT NOT NULL, org_id TEXT NOT NULL, kind TEXT NOT NULL,
  expires_at TEXT, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS targets (
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
  UNIQUE (org_id, name));
CREATE TABLE IF NOT EXISTS target_requests (
  target_id TEXT NOT NULL REFERENCES targets(id) ON DELETE CASCADE, org_id TEXT NOT NULL,
  at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS target_requests_at ON target_requests (target_id, at);
CREATE TABLE IF NOT EXISTS packs (
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL, name TEXT NOT NULL, body TEXT NOT NULL,
  UNIQUE (org_id, name));
CREATE TABLE IF NOT EXISTS cases (
  pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE, org_id TEXT NOT NULL,
  case_id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (pack_id, case_id));
CREATE TABLE IF NOT EXISTS pack_versions (
  pack_id TEXT NOT NULL REFERENCES packs(id) ON DELETE CASCADE, org_id TEXT NOT NULL,
  version INTEGER NOT NULL, body TEXT NOT NULL, cases TEXT NOT NULL,
  PRIMARY KEY (pack_id, version));
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL, created_at TEXT NOT NULL, body TEXT NOT NULL,
  cases TEXT NOT NULL, manifest TEXT);
CREATE TABLE IF NOT EXISTS results (
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE, org_id TEXT NOT NULL,
  case_id TEXT NOT NULL, subject TEXT NOT NULL, repeat INTEGER NOT NULL, at TEXT NOT NULL,
  expired INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL,
  PRIMARY KEY (run_id, case_id, subject, repeat));
CREATE TABLE IF NOT EXISTS jobs (
  run_id TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE, org_id TEXT NOT NULL,
  state TEXT NOT NULL, resume_at TEXT, created_at TEXT NOT NULL, worker TEXT, beat TEXT,
  body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS workers (id TEXT PRIMARY KEY, seen_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY, org_id TEXT NOT NULL,
  run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, body TEXT NOT NULL, content TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (
  n INTEGER PRIMARY KEY AUTOINCREMENT, org_id TEXT NOT NULL, body TEXT NOT NULL);
"""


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
        self._path.touch(mode=0o600)
        os.chmod(self._path, 0o600)
        with self._tx() as db:
            for statement in SCHEMA.split(";"):
                db.execute(statement)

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

    def save_org(self, org: Org) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute("INSERT OR REPLACE INTO orgs VALUES (?, ?)", (org.id, org.model_dump_json()))

    def org(self, org_id: str) -> Org:
        """See the port."""
        return self._one(Org, "organisation", "SELECT body FROM orgs WHERE id = ?", org_id)

    def allowed_providers(self, org_id: str) -> frozenset[str]:
        """See the port."""
        return self.org(org_id).settings.allowed_providers

    def orgs(self) -> list[Org]:
        """See the port."""
        return self._bodies(Org, "SELECT body FROM orgs ORDER BY id")

    def save_user(self, user: User) -> None:
        """See the port."""
        with self._tx() as db:
            row = (user.id, user.org_id, user.model_dump_json())
            db.execute("INSERT OR REPLACE INTO users VALUES (?, ?, ?)", row)

    def users(self) -> list[User]:
        """See the port."""
        return self._bodies(User, "SELECT body FROM users ORDER BY id")

    def save_token(self, token: Token, token_hash: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "INSERT INTO tokens VALUES (?, ?, ?, ?, ?, ?)",
                (token_hash, token.id, token.org_id, token.kind, _t(token.expires_at),
                 token.model_dump_json()),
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

    def tokens(self, org_id: str) -> list[Token]:
        """See the port."""
        sql = "SELECT body FROM tokens WHERE org_id = ? AND kind = 'api' ORDER BY rowid"
        return self._bodies(Token, sql, org_id)

    def delete_token(self, org_id: str, token_id: str) -> bool:
        """See the port."""
        with self._tx() as db:
            sql = "DELETE FROM tokens WHERE org_id = ? AND id = ?"
            return db.execute(sql, (org_id, token_id)).rowcount > 0

    def delete_sessions(self) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM tokens WHERE kind = 'session'")

    # ------------------------------------------------------------ targets

    def save_target(self, target: Target) -> None:
        """See the port."""
        row = (target.id, target.org_id, target.name, target.model_dump_json())
        try:
            with self._tx() as db:
                db.execute(
                    "INSERT INTO targets VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET name = excluded.name, body = excluded.body "
                    "WHERE org_id = excluded.org_id",
                    row,
                )
        except sqlite3.IntegrityError:
            raise Conflict(f"there is already a target called {target.name!r}") from None

    def target(self, org_id: str, target_id: str) -> Target:
        """See the port."""
        sql = "SELECT body FROM targets WHERE org_id = ? AND id = ?"
        return self._one(Target, "target", sql, org_id, target_id)

    def targets(self, org_id: str) -> list[Target]:
        """See the port."""
        return self._bodies(
            Target, "SELECT body FROM targets WHERE org_id = ? ORDER BY name", org_id
        )

    def delete_target(self, org_id: str, target_id: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM targets WHERE org_id = ? AND id = ?", (org_id, target_id))

    def count_request(
        self, org_id: str, target_id: str, now: datetime, cap: int
    ) -> datetime | None:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM target_requests WHERE at <= ?", (_t(now - DAY),))
            sql = "SELECT at FROM target_requests WHERE org_id = ? AND target_id = ? ORDER BY at"
            times = [r["at"] for r in db.execute(sql, (org_id, target_id))]
            if len(times) >= cap:
                return datetime.fromisoformat(times[len(times) - cap]) + DAY
            row = (target_id, org_id, _t(now))
            db.execute("INSERT INTO target_requests VALUES (?, ?, ?)", row)
        return None

    def requests_today(self, org_id: str, target_id: str, now: datetime) -> int:
        """See the port."""
        sql = "SELECT COUNT(*) FROM target_requests WHERE org_id = ? AND target_id = ? AND at > ?"
        return int(self._all(sql, org_id, target_id, _t(now - DAY))[0][0])

    # ------------------------------------------------------------ packs

    def save_pack(self, pack: ClientPack) -> None:
        """See the port."""
        try:
            with self._tx() as db:
                row = (pack.id, pack.org_id, pack.name, pack.model_dump_json())
                db.execute("INSERT INTO packs VALUES (?, ?, ?, ?)", row)
        except sqlite3.IntegrityError:
            raise Conflict(f"there is already a pack called {pack.name!r}") from None

    def packs(self, org_id: str) -> list[ClientPack]:
        """See the port."""
        return self._bodies(
            ClientPack, "SELECT body FROM packs WHERE org_id = ? ORDER BY name", org_id
        )

    def pack(self, org_id: str, pack_id: str) -> ClientPack:
        """See the port."""
        sql = "SELECT body FROM packs WHERE org_id = ? AND id = ?"
        return self._one(ClientPack, "pack", sql, org_id, pack_id)

    def delete_pack(self, org_id: str, pack_id: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute("DELETE FROM packs WHERE org_id = ? AND id = ?", (org_id, pack_id))

    def save_cases(self, org_id: str, pack_id: str, cases: Sequence[StoredClientCase]) -> None:
        """See the port."""
        self.pack(org_id, pack_id)
        with self._tx() as db:
            db.executemany(
                "INSERT INTO cases VALUES (?, ?, ?, ?) "
                "ON CONFLICT (pack_id, case_id) DO UPDATE SET body = excluded.body",
                [(pack_id, org_id, c.case.id, c.model_dump_json()) for c in cases],
            )

    def cases(self, org_id: str, pack_id: str) -> list[StoredClientCase]:
        """See the port."""
        self.pack(org_id, pack_id)
        sql = "SELECT body FROM cases WHERE org_id = ? AND pack_id = ? ORDER BY rowid"
        return self._bodies(StoredClientCase, sql, org_id, pack_id)

    def save_version(self, version: PackVersion, cases: Sequence[TestCase]) -> None:
        """See the port."""
        row = (version.pack_id, version.org_id, version.version, version.model_dump_json(),
               _cases_json(cases))  # fmt: skip
        try:
            with self._tx() as db:
                db.execute("INSERT INTO pack_versions VALUES (?, ?, ?, ?, ?)", row)
        except sqlite3.IntegrityError:
            raise Conflict("the pack changed at the same moment; try again") from None

    def versions(self, org_id: str, pack_id: str) -> list[PackVersion]:
        """See the port."""
        self.pack(org_id, pack_id)
        sql = "SELECT body FROM pack_versions WHERE org_id = ? AND pack_id = ? ORDER BY version"
        return self._bodies(PackVersion, sql, org_id, pack_id)

    def version_cases(self, org_id: str, pack_id: str, version: int) -> list[TestCase]:
        """See the port."""
        sql = "SELECT cases FROM pack_versions WHERE org_id = ? AND pack_id = ? AND version = ?"
        rows = self._all(sql, org_id, pack_id, version)
        if not rows:
            raise NotFound(f"the pack has no version {version}")
        return [TestCase.model_validate(c) for c in json.loads(rows[0]["cases"])]

    # ------------------------------------------------------------ runs

    def save_run(self, run: Run, cases: TestPack, job: Job) -> None:
        """See the port."""
        with self._tx() as db:
            row = (run.id, run.org_id, _t(run.created_at), run.model_dump_json(),
                   _cases_json(cases.cases))  # fmt: skip
            db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, NULL)", row)
            db.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, NULL, NULL, ?)",
                (run.id, run.org_id, job.state, None, _t(job.created_at), job.model_dump_json()),
            )

    def run(self, org_id: str, run_id: str) -> Run:
        """See the port."""
        return self._one(
            Run, "run", "SELECT body FROM runs WHERE org_id = ? AND id = ?", org_id, run_id
        )

    def runs(self, org_id: str) -> list[Run]:
        """See the port."""
        sql = "SELECT body FROM runs WHERE org_id = ? ORDER BY created_at DESC, id"
        return self._bodies(Run, sql, org_id)

    def run_cases(self, org_id: str, run_id: str) -> TestPack:
        """See the port."""
        run = self.run(org_id, run_id)
        rows = self._all("SELECT cases FROM runs WHERE org_id = ? AND id = ?", org_id, run_id)
        cases = [TestCase.model_validate(c) for c in json.loads(rows[0]["cases"])]
        return TestPack(name=run.pack_name, cases=cases)

    def save_manifest(self, org_id: str, manifest: RunManifest) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "UPDATE runs SET manifest = ? WHERE org_id = ? AND id = ?",
                (manifest.model_dump_json(), org_id, manifest.run_id),
            )

    def manifest(self, org_id: str, run_id: str) -> RunManifest | None:
        """See the port."""
        rows = self._all("SELECT manifest FROM runs WHERE org_id = ? AND id = ?", org_id, run_id)
        if not rows:
            raise NotFound("no such run")
        return RunManifest.model_validate_json(rows[0][0]) if rows[0][0] else None

    def save_result(self, org_id: str, run_id: str, result: CaseResult) -> None:
        """See the port. Anything that looks like a key is removed first."""
        clean = redact_result(result)
        row = (run_id, org_id, clean.case_id, clean.target, clean.repeat, _t(clean.started_at),
               clean.model_dump_json())  # fmt: skip
        try:
            with self._tx() as db:
                db.execute(
                    "INSERT OR REPLACE INTO results "
                    "(run_id, org_id, case_id, subject, repeat, at, body) VALUES (?,?,?,?,?,?,?)",
                    row,
                )
        except sqlite3.IntegrityError:  # deleted while the answer was on its way
            raise NotFound("the run was deleted") from None

    def results(self, org_id: str, run_id: str) -> list[CaseResult]:
        """See the port."""
        self.run(org_id, run_id)
        sql = (
            "SELECT body FROM results WHERE org_id = ? AND run_id = ? "
            "ORDER BY subject, case_id, repeat"
        )
        return self._bodies(CaseResult, sql, org_id, run_id)

    # ------------------------------------------------------------ jobs

    def job(self, org_id: str, run_id: str) -> Job:
        """See the port."""
        return self._one(
            Job, "run", "SELECT body FROM jobs WHERE org_id = ? AND run_id = ?", org_id, run_id
        )

    def claim_job(self, worker: str, now: datetime, stale_before: datetime) -> Job | None:
        """See the port. An organisation with a live running job gets no second one."""
        with self._tx() as db:
            row = db.execute(
                "SELECT body FROM jobs AS j WHERE ("
                "  state = 'queued' OR (state = 'paused_for_quota' AND resume_at <= :now)"
                "  OR (state = 'running' AND (beat IS NULL OR beat < :stale))"
                ") AND NOT EXISTS (SELECT 1 FROM jobs AS o WHERE o.org_id = j.org_id"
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

    def change_state(self, org_id: str, run_id: str, allowed: set[JobState], job: Job) -> bool:
        """See the port."""
        marks = ",".join("?" * len(allowed))
        with self._tx() as db:
            return (
                db.execute(
                    "UPDATE jobs SET state = ?, resume_at = ?, worker = NULL, body = ? "
                    f"WHERE org_id = ? AND run_id = ? AND state IN ({marks})",
                    (job.state, _t(job.resume_at), job.model_dump_json(), org_id, run_id,
                     *sorted(allowed)),
                ).rowcount
                > 0
            )  # fmt: skip

    # ------------------------------------------------------------ reports and audit

    def save_report(self, report: Report, content: str) -> None:
        """See the port."""
        with self._tx() as db:
            db.execute(
                "INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)",
                (report.id, report.org_id, report.run_id, _t(report.created_at),
                 report.model_dump_json(), content),
            )  # fmt: skip

    def reports(self, org_id: str) -> list[Report]:
        """See the port."""
        sql = "SELECT body FROM reports WHERE org_id = ? ORDER BY created_at DESC, id"
        return self._bodies(Report, sql, org_id)

    def report(self, org_id: str, report_id: str) -> tuple[Report, str]:
        """See the port."""
        sql = "SELECT body, content FROM reports WHERE org_id = ? AND id = ?"
        rows = self._all(sql, org_id, report_id)
        if not rows:
            raise NotFound("no such report")
        return Report.model_validate_json(rows[0]["body"]), rows[0]["content"]

    def add_audit(self, event: AuditEvent) -> None:
        """See the port."""
        with self._tx() as db:
            row = (event.org_id, event.model_dump_json())
            db.execute("INSERT INTO audit (org_id, body) VALUES (?, ?)", row)

    def audit(self, org_id: str, limit: int) -> list[AuditEvent]:
        """See the port."""
        sql = "SELECT body FROM audit WHERE org_id = ? ORDER BY n DESC LIMIT ?"
        return self._bodies(AuditEvent, sql, org_id, limit)

    # ------------------------------------------------------------ deletion

    def expire_answers(self, org_id: str, before: datetime, note: str) -> int:
        """See the port."""
        with self._tx() as db:
            rows = db.execute(
                "SELECT rowid, run_id, body FROM results "
                "WHERE org_id = ? AND at < ? AND expired = 0",
                (org_id, _t(before)),
            ).fetchall()
            for row in rows:
                blank = blank_answers(CaseResult.model_validate_json(row["body"]), note)
                db.execute(
                    "UPDATE results SET body = ?, expired = 1 WHERE rowid = ?",
                    (blank.model_dump_json(), row["rowid"]),
                )
            sql = "DELETE FROM reports WHERE org_id = ? AND created_at < ?"
            gone = db.execute(sql, (org_id, _t(before))).rowcount
            for run_id in {r["run_id"] for r in rows}:  # newer reports can quote these answers
                db.execute("DELETE FROM reports WHERE run_id = ?", (run_id,))
        if rows or gone:
            self._compact()
        return len(rows)

    def delete_org_data(self, org_id: str) -> Deleted:
        """See the port."""
        tables = {
            "answers": "results", "reports": "reports", "runs": "runs", "cases": "cases",
            "packs": "packs", "targets": "targets",
        }  # fmt: skip
        with self._tx() as db:
            counts = {
                name: db.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE org_id = ?", (org_id,)
                ).fetchone()[0]
                for name, table in tables.items()
            }
            for table in (*tables.values(), "jobs", "pack_versions", "target_requests", "audit"):
                db.execute(f"DELETE FROM {table} WHERE org_id = ?", (org_id,))
        self._compact()
        return Deleted(**counts)

    def _compact(self) -> None:
        """Rewrite the file without the deleted pages."""
        try:
            with self._open() as db:
                db.execute("VACUUM")
        except sqlite3.OperationalError as exc:
            raise Invalid(f"deleted, but the file could not be compacted yet: {exc}") from exc
