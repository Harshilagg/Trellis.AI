"""CaseRepository on Firestore, with a daily budget shared by everyone using the project.

Every write batch also adds to `usage/{date}` (date in US Pacific time, when Google resets the
free quota), so the count and the work are saved together or not at all.
"""

from __future__ import annotations

import json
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
from trellis_data.domain.tags import StoredCase

CASES = "cases"
REVISIONS = "revisions"
USAGE = "usage"
CASES_PER_BATCH = 100
MAX_DOCUMENT_BYTES = 900_000  # Firestore's limit is 1 MiB
TIMEOUT_S = 60
PACIFIC = ZoneInfo("America/Los_Angeles")


def _now() -> datetime:
    return datetime.now(UTC)


class FirestoreBudget:
    """Counts reads and writes against the daily caps before they happen."""

    def __init__(
        self, client: Any, config: FirestoreConfig, now: Callable[[], datetime] = _now
    ) -> None:
        self._client = client
        self._caps = {"reads": config.max_reads_per_day, "writes": config.max_writes_per_day}
        self._now = now
        self._day = ""
        self._used = {"reads": 0, "writes": 0}
        self._unsaved = {"reads": 0, "writes": 0}

    def _ref(self) -> Any:
        """Today's counter document; loads it when the day changes."""
        day = self._now().astimezone(PACIFIC).date().isoformat()
        ref = self._client.collection(USAGE).document(day)
        if day != self._day:
            stored = ref.get(timeout=TIMEOUT_S).to_dict() or {}
            self._day = day
            self._used = {k: int(stored.get(k, 0)) for k in self._caps}
            self._unsaved = {k: 0 for k in self._caps}
            self._add("reads", 1)
        return ref

    def _add(self, kind: str, count: int) -> None:
        self._used[kind] += count
        self._unsaved[kind] += count

    def left(self) -> dict[str, int]:
        """Reads and writes still allowed today."""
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
    """The JSON body of cases/{id} (without the server timestamp)."""
    data = case.model_dump(mode="json")
    data |= {"content_hash": case.content_hash, "record_hash": case.record_hash}
    check_storable(case.id, data)
    return data


class FirestoreStore:
    """cases/{id}, with replaced versions kept in cases/{id}/revisions/{content_hash}."""

    def __init__(self, client: Any, budget: FirestoreBudget) -> None:
        self._client = client
        self._budget = budget

    def get(self, ids: Collection[str]) -> dict[str, StoredCase]:
        """The cases that exist among these ids."""
        refs = [self._client.collection(CASES).document(i) for i in ids]
        self._budget.spend("reads", len(refs))
        return {c.id: c for c in map(self._parse, self._existing(refs))}

    def query(self, sector: str | None = None, pool: str | None = None) -> list[StoredCase]:
        """Cases matching every given filter, ordered by id."""
        found: Any = self._client.collection(CASES)
        for name, value in (("sector", sector), ("pool", pool)):
            if value is not None:
                found = found.where(filter=firestore.FieldFilter(f"tags.{name}", "==", value))
        return sorted(map(self._parse, self._stream(found)), key=lambda c: c.id)

    def record_hashes(self) -> dict[str, str]:
        """Case id -> record hash (one read per case, but little data)."""
        rows = self._stream(self._client.collection(CASES).select(["record_hash"]))
        return {r.id: str((r.to_dict() or {}).get("record_hash", "")) for r in rows}

    def upsert_many(self, cases: Sequence[StoredCase], seen: Mapping[str, str]) -> None:
        """Save cases in batches; a batch is saved whole or not at all (see the port)."""
        for case in cases:
            if case.tags.restricted:
                raise StorageError(f"{case.id} is restricted and must never leave this computer")
        documents = {c.id: to_document(c) for c in cases}
        for start in range(0, len(cases), CASES_PER_BATCH):
            self._write(cases[start : start + CASES_PER_BATCH], documents, seen)

    def put_documents(self, collection: str, documents: Mapping[str, Mapping[str, Any]]) -> None:
        """Replace small reference documents (taxonomy, sources)."""
        for doc_id, data in documents.items():
            check_storable(doc_id, data)
        batch = self._client.batch()
        self._budget.spend("writes", len(documents))
        for doc_id, data in documents.items():
            batch.set(self._client.collection(collection).document(doc_id), dict(data))
        self._commit(batch)

    def _write(
        self,
        cases: Sequence[StoredCase],
        documents: Mapping[str, dict[str, Any]],
        seen: Mapping[str, str],
    ) -> None:
        refs = {c.id: self._client.collection(CASES).document(c.id) for c in cases}
        self._budget.spend("reads", len(refs))
        current = {s.id: s for s in self._existing(list(refs.values()))}
        batch = self._client.batch()
        writes = 0
        for case in cases:
            snapshot = current.get(case.id)
            old = (snapshot.to_dict() or {}) if snapshot is not None else None
            if (old.get("record_hash") if old is not None else None) != seen.get(case.id):
                raise ConflictError(f"{case.id} changed since it was read; read it again")
            ref = refs[case.id]
            data = {**documents[case.id], "updated_at": firestore.SERVER_TIMESTAMP}
            writes += 1
            if snapshot is None or old is None:
                batch.create(ref, data)
                continue
            if old["content_hash"] != case.content_hash:
                batch.set(ref.collection(REVISIONS).document(old["content_hash"]), old)
                writes += 1
            unchanged = self._client.write_option(last_update_time=snapshot.update_time)
            batch.update(ref, data, option=unchanged)
        self._budget.spend("writes", writes)
        self._commit(batch)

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
            raise StorageError(f"can't read from Firestore ({type(exc).__name__})") from exc

    def _stream(self, query: Any) -> list[Any]:
        """Read a query, never past today's cap."""
        left = self._budget.left()["reads"]
        try:
            rows = list(query.limit(left + 1).stream(timeout=TIMEOUT_S)) if left else [None]
        except (GoogleAPICallError, RetryError) as exc:
            raise StorageError(f"can't read from Firestore ({type(exc).__name__})") from exc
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
