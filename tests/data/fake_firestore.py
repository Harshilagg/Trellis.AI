"""An in-memory stand-in for the Firestore client calls that FirestoreStore makes."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace
from typing import Any

from google.api_core.exceptions import AlreadyExists, FailedPrecondition
from google.cloud.firestore import SERVER_TIMESTAMP


class Snapshot:
    def __init__(self, ref: Ref, row: tuple[dict[str, Any], int] | None) -> None:
        self.reference = ref
        self.id, self.exists = ref.id, row is not None
        self._data = copy.deepcopy(row[0]) if row else None
        self.update_time = row[1] if row else None

    def to_dict(self) -> dict[str, Any] | None:
        return self._data


class Ref:
    def __init__(self, client: FakeClient, path: str) -> None:
        self.client, self.path, self.id = client, path, path.split("/")[-1]

    def collection(self, name: str) -> Query:
        return Query(self.client, f"{self.path}/{name}")

    def get(self, timeout: float) -> Snapshot:
        self.client.reads += 1
        return Snapshot(self, self.client.rows.get(self.path))


class Query:
    def __init__(self, client: FakeClient, path: str, filters: Any = (), top: int = 10**9) -> None:
        self.client, self.path, self.filters, self.top = client, path, filters, top

    def document(self, doc_id: str) -> Ref:
        return Ref(self.client, f"{self.path}/{doc_id}")

    def select(self, fields: list[str]) -> Query:
        return self

    def where(self, filter: Any) -> Query:
        return Query(self.client, self.path, (*self.filters, filter), self.top)

    def limit(self, top: int) -> Query:
        return Query(self.client, self.path, self.filters, top)

    def stream(self, timeout: float) -> list[Snapshot]:
        found = []
        for path, row in self.client.rows.items():
            if self._holds(path) and all(
                self._passes(self._value(row[0], f.field_path), f) for f in self.filters
            ):
                found.append(Snapshot(Ref(self.client, path), row))
        self.client.reads += len(found[: self.top])
        return found[: self.top]

    @staticmethod
    def _passes(value: Any, only: Any) -> bool:
        return bool(value > only.value if only.op_string == ">" else value == only.value)

    def count(self, alias: str) -> Any:
        found = sum(self._holds(p) for p in self.client.rows)
        return SimpleNamespace(get=lambda timeout: [[SimpleNamespace(value=found)]])

    def _holds(self, path: str) -> bool:
        parent = path.rsplit("/", 1)[0]
        return parent == self.path

    @staticmethod
    def _value(data: Any, path: str) -> Any:
        for part in path.split("."):
            data = data[part]
        return data


class Group(Query):
    """collection_group(name): every collection with that name, at any depth."""

    def _holds(self, path: str) -> bool:
        return path.split("/")[-2] == self.path

    def limit(self, top: int) -> Query:
        return Group(self.client, self.path, self.filters, top)


class Batch:
    def __init__(self, client: FakeClient) -> None:
        self.client, self.ops = client, []  # type: ignore[var-annotated]

    def create(self, ref: Ref, data: dict[str, Any]) -> None:
        self.ops.append(("create", ref, data, None))

    def set(self, ref: Ref, data: dict[str, Any], merge: bool = False) -> None:
        self.ops.append(("merge" if merge else "set", ref, data, None))

    def update(self, ref: Ref, data: dict[str, Any], option: Any) -> None:
        self.ops.append(("update", ref, data, option))

    def delete(self, ref: Ref, option: Any = None) -> None:
        self.ops.append(("delete", ref, {}, option))

    def commit(self, timeout: float) -> None:
        if self.client.before_commit:
            self.client.before_commit.pop()()
        rows = dict(self.client.rows)
        for kind, ref, data, option in self.ops:
            old = rows.get(ref.path)
            if kind == "create" and old:
                raise AlreadyExists("exists")
            if kind == "update" and (old is None or old[1] != option):
                raise FailedPrecondition("stale")
            if kind == "delete":
                if option is not None and (old is None or old[1] != option):
                    raise FailedPrecondition("stale")
                rows.pop(ref.path, None)
                continue
            base = dict(old[0]) if old and kind in ("merge", "update") else {}
            for key, value in data.items():
                if value is SERVER_TIMESTAMP:
                    value = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(
                        seconds=self.client.commits
                    )
                added = getattr(value, "value", None) if kind == "merge" else None
                base[key] = value if added is None else base.get(key, 0) + added
            rows[ref.path] = (copy.deepcopy(base), next(self.client.clock))
        self.client.rows = rows
        self.client.writes += len(self.ops)
        self.client.commits += 1


class FakeClient:
    def __init__(self) -> None:
        self.rows: dict[str, tuple[dict[str, Any], int]] = {}
        self.clock = count(1)
        self.reads = self.writes = self.commits = 0
        self.before_commit: list[Any] = []

    def collection(self, name: str) -> Query:
        return Query(self, name)

    def collection_group(self, name: str) -> Query:
        return Group(self, name)

    def document(self, path: str) -> Ref:
        return Ref(self, path)

    def batch(self) -> Batch:
        return Batch(self)

    def write_option(self, last_update_time: Any) -> Any:
        return last_update_time

    def get_all(self, refs: list[Ref], timeout: float) -> list[Snapshot]:
        return [r.get(timeout) for r in refs]
