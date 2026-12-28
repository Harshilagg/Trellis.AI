"""CaseRepository on Firestore, with a daily budget shared by everyone using the project.

    cases/{sector}                                               summary of the sector
    cases/{sector}/{subsector}/{task}                            summary of the task
    cases/{sector}/{subsector}/{task}/items/{case_id}            one case
    cases/{sector}/{subsector}/{task}/items/{case_id}/revisions/{content_hash}   old versions

    state/{sector}                                               a change counter per task
    packs/{name}/versions/{n}/chunks/{i}                         case versions in a pack

Folder names come only from the taxonomy. A case id exists once across all sectors.

Every write batch also adds to `usage/{date}` (date in US Pacific time, when Google resets the
free quota), so the count and the work are saved together or not at all.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from google.api_core.exceptions import (
    AlreadyExists,
    FailedPrecondition,
    GoogleAPICallError,
    NotFound,
    RetryError,
)
from google.cloud import firestore

from trellis_data.config.yaml_taxonomy import FirestoreConfig
from trellis_data.domain.errors import ConflictError, StorageCapReached, StorageError
from trellis_data.domain.tags import CaseTags, Located, StoredCase, Taxonomy, case_path, located
from trellis_data.packs.shared_pack import PackEntry, PackManifest

CASES = "cases"
ITEMS = "items"
REVISIONS = "revisions"
PACKS = "packs"
STATE = "state"
ENTRIES_PER_CHUNK = 4000  # about 400 KB
USAGE = "usage"
CASES_PER_BATCH = 100
MAX_DOCUMENT_BYTES = 900_000  # Firestore's limit is 1 MiB
TIMEOUT_S = 60
PACIFIC = ZoneInfo("America/Los_Angeles")


def _now() -> datetime:
    return datetime.now(UTC)


class FirestoreBudget:
    """Counts reads, writes and deletes against the daily caps before they happen."""

    def __init__(
        self, client: Any, config: FirestoreConfig, now: Callable[[], datetime] = _now
    ) -> None:
        self._client = client
        self._caps = {
            "reads": config.max_reads_per_day,
            "writes": config.max_writes_per_day,
            "deletes": config.max_deletes_per_day,
        }
        self._now = now
        self._day = ""
        self._used = {k: 0 for k in self._caps}
        self._unsaved = {k: 0 for k in self._caps}

    def _ref(self) -> Any:
        """Today's counter document; loads it when the day changes."""
        day = self._now().astimezone(PACIFIC).date().isoformat()
        ref = self._client.collection(USAGE).document(day)
        if day != self._day:
            try:
                stored = ref.get(timeout=TIMEOUT_S).to_dict() or {}
            except (GoogleAPICallError, RetryError) as exc:
                raise StorageError(_unreadable(exc)) from exc
            self._day = day
            self._used = {k: int(stored.get(k, 0)) for k in self._caps}
            self._unsaved = {k: 0 for k in self._caps}
            self._add("reads", 1)
        return ref

    def _add(self, kind: str, count: int) -> None:
        self._used[kind] += count
        self._unsaved[kind] += count

    def left(self) -> dict[str, int]:
        """Operations still allowed today."""
        self._ref()
        return {k: max(0, cap - self._used[k]) for k, cap in self._caps.items()}

    def spend(self, kind: str, count: int) -> None:
        """Reserve operations, or stop before making them."""
        left = self.left()[kind]
        if count > left:
            raise StorageCapReached(
                f"today's Firestore {kind} are used up ({left} left, {count} needed); "
                "run the same command again after midnight US Pacific time"
            )
        self._add(kind, count)

    def save_with(self, batch: Any) -> None:
        """Add everything not saved yet to the shared counter, inside this batch."""
        ref = self._ref()
        self.spend("writes", 1)
        batch.set(ref, {k: firestore.Increment(v) for k, v in self._unsaved.items()}, merge=True)

    @property
    def has_unsaved(self) -> bool:
        """Operations not yet added to the shared counter."""
        return any(self._unsaved.values())

    def saved(self) -> None:
        """The batch was committed."""
        self._unsaved = {k: 0 for k in self._unsaved}


def _nested_array(value: Any, inside: bool = False) -> bool:
    if isinstance(value, list):
        return inside or any(_nested_array(v, True) for v in value)
    if isinstance(value, dict):
        return any(_nested_array(v) for v in value.values())
    return False


def check_storable(doc_id: str, data: Mapping[str, Any]) -> None:
    """Firestore can't hold arrays directly inside arrays, or documents over 1 MiB."""
    if _nested_array(dict(data)):
        raise StorageError(f"{doc_id}: a list inside a list can't be stored in Firestore")
    if len(json.dumps(data, ensure_ascii=False).encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise StorageError(f"{doc_id}: too large for one Firestore document")


def to_document(case: StoredCase) -> dict[str, Any]:
    """The JSON body of one case (without the server timestamp)."""
    data = case.model_dump(mode="json")
    data |= {"content_hash": case.content_hash, "record_hash": case.record_hash}
    check_storable(case.id, data)
    return data


def _counts(tags: Sequence[CaseTags]) -> dict[str, Any]:
    return {
        "cases": len(tags),
        "by_pool": dict(Counter(t.pool.value for t in tags)),
        "by_review_status": dict(Counter(t.review_status.value for t in tags)),
        "by_origin": dict(Counter(t.origin.value for t in tags)),
        "restricted": sum(t.restricted for t in tags),
    }


def summaries(taxonomy: Taxonomy, tags: Sequence[CaseTags]) -> dict[str, dict[str, Any]]:
    """Document path -> summary, for every sector and every task (empty ones too)."""
    out: dict[str, dict[str, Any]] = {}
    for sector in taxonomy.sectors.values():
        mine = [t for t in tags if t.sector == sector.sector]
        out[f"{CASES}/{sector.sector}"] = {
            "title": sector.title,
            "subsectors": {
                name: {
                    "title": sub.title,
                    "status": sub.status,
                    "cases": sum(t.subsector == name for t in mine),
                }
                for name, sub in sector.subsectors.items()
            },
            **_counts(mine),
        }
        for name, sub in sector.subsectors.items():
            for task in sub.tasks:
                here = [t for t in mine if (t.subsector, t.task) == (name, task)]
                out[f"{CASES}/{sector.sector}/{name}/{task}"] = {
                    "status": sub.status,
                    **_counts(here),
                }
    return out


def _unreadable(exc: Exception) -> str:
    return (
        f"can't read from Firestore ({type(exc).__name__}); "
        "add --offline to use the local copy instead"
    )


def task_key(subsector: str, task: str) -> str:
    """The name of a task's change counter."""
    return f"{subsector}__{task}"


def _plain(row: Any) -> dict[str, Any]:
    return {k: v for k, v in (row.to_dict() or {}).items() if k != "updated_at"}


class FirestoreStore:
    """Cases in taxonomy folders; see the layout at the top of this file."""

    def __init__(self, client: Any, budget: FirestoreBudget, taxonomy: Taxonomy) -> None:
        self._client = client
        self._budget = budget
        self._taxonomy = taxonomy

    # ------------------------------------------------------------ reading

    def _locate(self) -> dict[str, Located]:
        """Every stored case by id (one read each, but little data)."""
        found: dict[str, Located] = {}
        rows = self._stream(self._client.collection_group(ITEMS).select(["record_hash", "tags"]))
        for row in rows:
            path, data = row.reference.path, row.to_dict() or {}
            if row.id in found:
                raise StorageError(f"{row.id} is stored twice: {found[row.id].path} and {path}")
            try:
                tags = CaseTags.model_validate(data["tags"])
                found[row.id] = Located(path, str(data["record_hash"]), tags)
            except (KeyError, ValueError) as exc:
                raise StorageError(f"{path}: stored case is not valid") from exc
        return found

    def get(self, ids: Collection[str]) -> dict[str, StoredCase]:
        """The cases that exist among these ids."""
        where = self._locate()
        refs = [self._client.document(where[i].path) for i in ids if i in where]
        self._budget.spend("reads", len(refs))
        return {c.id: c for c in map(self._parse, self._existing(refs))}

    def query(self, sector: str | None = None, pool: str | None = None) -> list[StoredCase]:
        """Cases matching every given filter, ordered by id."""
        if sector is None and pool is None:
            rows = self._stream(self._client.collection_group(ITEMS))
        else:
            # Task by task: filtering a collection group would need an extra index.
            rows = []
            for name, tree in self._taxonomy.sectors.items():
                if sector not in (None, name):
                    continue
                for subsector, branch in tree.subsectors.items():
                    for task in branch.tasks:
                        path = f"{CASES}/{name}/{subsector}/{task}"
                        items = self._client.document(path).collection(ITEMS)
                        if pool is not None:
                            only = firestore.FieldFilter("tags.pool", "==", pool)
                            items = items.where(filter=only)
                        rows += self._stream(items)
        return sorted(map(self._parse, rows), key=lambda c: c.id)

    def record_hashes(self) -> dict[str, str]:
        """Case id -> record hash."""
        return {i: found.record_hash for i, found in self._locate().items()}

    # ------------------------------------------------------------ writing

    def upsert_many(
        self,
        cases: Sequence[StoredCase],
        seen: Mapping[str, str],
        where: Mapping[str, Located] | None = None,
    ) -> None:
        """Save cases in batches; a batch is saved whole or not at all (see the port).

        A case whose home changed is moved with its revisions in the same batch. `where` saves
        one read per stored case if the caller already knows where they are.
        """
        self._check_homes(cases)
        documents = {c.id: to_document(c) for c in cases}
        where = self._locate() if where is None else where
        for start in range(0, len(cases), CASES_PER_BATCH):
            self._write(cases[start : start + CASES_PER_BATCH], documents, seen, where)

    def _check_homes(self, cases: Sequence[StoredCase]) -> None:
        problems = [f"{c.id}: {p}" for c in cases for p in self._taxonomy.check(c.tags)]
        if problems:
            raise StorageError("not in the taxonomy: " + "; ".join(problems[:10]))
        repeated = [i for i, n in Counter(c.id for c in cases).items() if n > 1]
        if repeated:
            raise StorageError(f"case ids used twice: {', '.join(repeated[:10])}")

    def put_documents(self, collection: str, documents: Mapping[str, Mapping[str, Any]]) -> None:
        """Replace small reference documents (taxonomy, sources)."""
        self._replace({f"{collection}/{k}": v for k, v in documents.items()})

    def write_summaries(self, where: Mapping[str, Located] | None = None) -> None:
        """Recount every sector and task from what is stored."""
        where = self._locate() if where is None else where
        tags = [found.tags for found in where.values()]
        self._replace(summaries(self._taxonomy, tags))

    def _replace(self, documents: Mapping[str, Mapping[str, Any]]) -> None:
        for path, data in documents.items():
            check_storable(path, data)
        batch = self._client.batch()
        self._budget.spend("writes", len(documents))
        for path, data in documents.items():
            batch.set(self._client.document(path), dict(data))
        self._commit(batch)

    def _write(
        self,
        cases: Sequence[StoredCase],
        documents: Mapping[str, dict[str, Any]],
        seen: Mapping[str, str],
        where: Mapping[str, Located],
    ) -> None:
        old_refs = [self._client.document(where[c.id].path) for c in cases if c.id in where]
        self._budget.spend("reads", len(old_refs))
        current = {s.id: s for s in self._existing(old_refs)}
        batch = self._client.batch()
        writes = deletes = 0
        for case in cases:
            snapshot = current.get(case.id)
            old = (snapshot.to_dict() or {}) if snapshot is not None else None
            if (old.get("record_hash") if old is not None else None) != seen.get(case.id):
                raise ConflictError(f"{case.id} changed since it was read; read it again")
            ref = self._client.document(case_path(case))
            data = {**documents[case.id], "updated_at": firestore.SERVER_TIMESTAMP}
            writes += 1
            if snapshot is None or old is None:
                batch.create(ref, data)
                continue
            if old["content_hash"] != case.content_hash:
                batch.set(ref.collection(REVISIONS).document(old["content_hash"]), old)
                writes += 1
            unchanged = self._client.write_option(last_update_time=snapshot.update_time)
            if snapshot.reference.path == ref.path:
                batch.update(ref, data, option=unchanged)
                continue
            batch.create(ref, data)
            for revision in self._stream(snapshot.reference.collection(REVISIONS)):
                batch.set(ref.collection(REVISIONS).document(revision.id), revision.to_dict())
                batch.delete(revision.reference)
                writes += 1
                deletes += 1
            batch.delete(snapshot.reference, option=unchanged)
            deletes += 1
        writes += self._count_changes(batch, cases, where)
        self._budget.spend("writes", writes)
        self._budget.spend("deletes", deletes)
        self._commit(batch)

    def _count_changes(
        self, batch: Any, cases: Sequence[StoredCase], where: Mapping[str, Located]
    ) -> int:
        """Bump the counter of every task touched, in the same batch; returns the writes."""
        homes = [c.tags for c in cases] + [where[c.id].tags for c in cases if c.id in where]
        touched: dict[str, dict[str, Any]] = {}
        for t in homes:
            touched.setdefault(t.sector, {})[task_key(t.subsector, t.task)] = firestore.Increment(1)
        for sector, tasks in touched.items():
            batch.set(self._client.document(f"{STATE}/{sector}"), tasks, merge=True)
        return len(touched)

    # ------------------------------------------------------------ what a local copy needs

    def change_counts(self, sector: str) -> dict[str, int]:
        """Task key -> how often its cases changed (one read)."""
        self._budget.spend("reads", 1)
        try:
            row = self._client.document(f"{STATE}/{sector}").get(timeout=TIMEOUT_S)
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(_unreadable(exc)) from exc
        return {k: int(v) for k, v in (row.to_dict() or {}).items()}

    def changed_since(
        self, sector: str, subsector: str, task: str, after: str | None
    ) -> tuple[list[StoredCase], str | None]:
        """A task's cases saved after this time (all if None), and the newest save time."""
        items = self._client.document(f"{CASES}/{sector}/{subsector}/{task}").collection(ITEMS)
        if after is not None:
            newer = firestore.FieldFilter("updated_at", ">", datetime.fromisoformat(after))
            items = items.where(filter=newer)
        rows = self._stream(items)
        times = [t.isoformat() for t in ((r.to_dict() or {}).get("updated_at") for r in rows) if t]
        return [self._parse(r) for r in rows], max(times, default=after)

    def old_version(self, at: Located, content_hash: str) -> StoredCase | None:
        """An earlier version of a case, if it was kept."""
        ref = self._client.document(at.path).collection(REVISIONS).document(content_hash)
        self._budget.spend("reads", 1)
        found = list(self._existing([ref]))
        return self._parse(found[0]) if found else None

    def count_cases(self) -> int:
        """How many cases are stored (one read per 1,000)."""
        query = self._client.collection_group(ITEMS).count(alias="n")
        try:
            total = int(query.get(timeout=TIMEOUT_S)[0][0].value)
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(_unreadable(exc)) from exc
        self._budget.spend("reads", max(1, -(-total // 1000)))
        return total

    def save_usage(self) -> None:
        """Add this command's reads to the shared counter."""
        if self._budget.has_unsaved:
            self._commit(self._client.batch())

    # ------------------------------------------------------------ packs

    def latest_pack(self, name: str) -> int:
        """The newest version of a pack (0 = none)."""
        self._budget.spend("reads", 1)
        found = list(self._existing([self._client.document(f"{PACKS}/{name}")]))
        return int((found[0].to_dict() or {})["latest"]) if found else 0

    def save_pack(self, manifest: PackManifest) -> None:
        """Store a new version; an existing one is never replaced."""
        entries = [f"{e.id} {e.content_hash}" for e in manifest.cases]
        chunks = [
            entries[i : i + ENTRIES_PER_CHUNK] for i in range(0, len(entries), ENTRIES_PER_CHUNK)
        ]
        ref = self._client.document(f"{PACKS}/{manifest.name}/versions/{manifest.version}")
        batch = self._client.batch()
        self._budget.spend("writes", len(chunks) + 2)
        about = {"created_on": manifest.created_on.isoformat(), "cases": len(entries)}
        batch.create(ref, about)
        for i, chunk in enumerate(chunks):
            batch.create(ref.collection("chunks").document(f"{i:04d}"), {"entries": chunk})
        latest = self._client.document(f"{PACKS}/{manifest.name}")
        batch.set(latest, {"latest": manifest.version})
        self._commit(batch)

    def load_pack(self, name: str, version: int) -> PackManifest:
        """Read one version of a pack."""
        ref = self._client.document(f"{PACKS}/{name}/versions/{version}")
        self._budget.spend("reads", 1)
        found = list(self._existing([ref]))
        if not found:
            raise StorageError(f"there is no pack {name}@{version}")
        about = found[0].to_dict() or {}
        chunks = sorted(self._stream(ref.collection("chunks")), key=lambda r: str(r.id))
        entries = [e.split(" ") for c in chunks for e in (c.to_dict() or {})["entries"]]
        if len(entries) != about["cases"]:
            raise StorageError(f"{name}@{version} is incomplete")
        return PackManifest(
            name=name,
            version=version,
            created_on=about["created_on"],
            cases=[PackEntry(id=i, content_hash=h) for i, h in entries],
        )

    # ------------------------------------------------------------ backup and restore

    def other_documents(self) -> dict[str, dict[str, Any]]:
        """Everything worth a backup besides the current cases: path -> data."""
        client = self._client
        queries = [client.collection_group(REVISIONS), client.collection("sources")]
        queries += [client.collection(PACKS)]
        queries += [client.collection_group("versions"), client.collection_group("chunks")]
        return {r.reference.path: _plain(r) for q in queries for r in self._stream(q)}

    def create_missing(
        self, cases: Sequence[StoredCase], documents: Mapping[str, Mapping[str, Any]]
    ) -> tuple[int, list[str]]:
        """Put back what is missing. Returns (documents created, paths that exist but differ).

        Nothing that exists is ever overwritten.
        """
        self._check_homes(cases)
        where = self._locate()
        differ = [c.id for c in cases if c.id in where and where[c.id] != located([c])[c.id]]
        new = [c for c in cases if c.id not in where]
        self.upsert_many(new, {}, where)
        refs = [self._client.document(path) for path in documents]
        self._budget.spend("reads", len(refs))
        stored = {r.reference.path: _plain(r) for r in self._existing(refs)}
        differ += [p for p, data in documents.items() if p in stored and stored[p] != data]
        missing = [p for p in documents if p not in stored]
        for start in range(0, len(missing), CASES_PER_BATCH):
            batch = self._client.batch()
            paths = missing[start : start + CASES_PER_BATCH]
            self._budget.spend("writes", len(paths))
            for path in paths:
                batch.create(self._client.document(path), dict(documents[path]))
            self._commit(batch)
        return len(new) + len(missing), differ

    # ------------------------------------------------------------ helpers

    def _commit(self, batch: Any) -> None:
        self._budget.save_with(batch)
        try:
            batch.commit(timeout=TIMEOUT_S)
        except (AlreadyExists, FailedPrecondition, NotFound) as exc:
            raise ConflictError("a case changed while saving; nothing in this batch saved") from exc
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(f"Firestore refused the write ({type(exc).__name__})") from exc
        self._budget.saved()

    def _existing(self, refs: list[Any]) -> Iterable[Any]:
        try:
            return [s for s in self._client.get_all(refs, timeout=TIMEOUT_S) if s.exists]
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(_unreadable(exc)) from exc

    def _stream(self, query: Any) -> list[Any]:
        """Read a query, never past today's cap."""
        left = self._budget.left()["reads"]
        try:
            rows = list(query.limit(left + 1).stream(timeout=TIMEOUT_S)) if left else [None]
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(_unreadable(exc)) from exc
        self._budget.spend("reads", max(1, len(rows)))
        return rows

    @staticmethod
    def _parse(snapshot: Any) -> StoredCase:
        data = snapshot.to_dict() or {}
        try:
            case = StoredCase.model_validate({"case": data["case"], "tags": data["tags"]})
        except (KeyError, ValueError) as exc:
            raise StorageError(f"{snapshot.id}: stored case is not valid") from exc
        if case.record_hash != data.get("record_hash"):
            raise StorageError(f"{snapshot.id}: stored case doesn't match its hash")
        return case
