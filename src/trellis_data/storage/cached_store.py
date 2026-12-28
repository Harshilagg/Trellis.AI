"""The shared cases through the local cache. With no remote, this is offline mode."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date
from typing import Any, Protocol

from trellis_core.domain.cases import TestPack
from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import Located, StoredCase, Taxonomy, located
from trellis_data.packs.shared_pack import PackManifest, new_version, parse_ref, to_pack
from trellis_data.storage.case_cache import CaseCache

OFFLINE_WRITE = "you are offline: cases can be read but not changed"


class Remote(Protocol):
    """What the cache needs from FirestoreStore."""

    def change_counts(self, sector: str) -> dict[str, int]:
        """Task key -> how often its cases changed."""
        ...

    def changed_since(
        self, sector: str, subsector: str, task: str, after: str | None
    ) -> tuple[list[StoredCase], str | None]:
        """A task's cases saved after a time, and the newest save time."""
        ...

    def old_version(self, at: Located, content_hash: str) -> StoredCase | None:
        """An earlier version of a case."""
        ...

    def count_cases(self) -> int:
        """How many cases are stored."""
        ...

    def save_usage(self) -> None:
        """Add this command's reads to the shared counter."""
        ...

    def upsert_many(
        self,
        cases: Sequence[StoredCase],
        seen: Mapping[str, str],
        where: Mapping[str, Located] | None = None,
    ) -> None:
        """Save cases."""
        ...

    def write_summaries(self, where: Mapping[str, Located] | None = None) -> None:
        """Recount the summaries."""
        ...

    def put_documents(self, collection: str, documents: Mapping[str, Mapping[str, Any]]) -> None:
        """Replace small reference documents."""
        ...

    def latest_pack(self, name: str) -> int:
        """The newest version of a pack (0 = none)."""
        ...

    def save_pack(self, manifest: PackManifest) -> None:
        """Store a new pack version."""
        ...

    def load_pack(self, name: str, version: int) -> PackManifest:
        """Read a pack version."""
        ...

    def other_documents(self) -> dict[str, dict[str, Any]]:
        """Everything worth a backup besides the current cases."""
        ...

    def create_missing(
        self, cases: Sequence[StoredCase], documents: Mapping[str, Mapping[str, Any]]
    ) -> tuple[int, list[str]]:
        """Create what is missing; overwrite nothing."""
        ...


class CachedCases:
    """A SharedCaseRepository. Reads come from the cache after downloading what changed."""

    def __init__(
        self,
        cache: CaseCache,
        remote: Remote | None,
        taxonomy: Taxonomy,
        check_writable: Callable[[], None] = lambda: None,
    ) -> None:
        """check_writable: raises if the database isn't safe to write to."""
        self._cache = cache
        self._remote = remote
        self._taxonomy = taxonomy
        self._check_writable = check_writable

    @property
    def offline(self) -> bool:
        """True if only the cache is used."""
        return self._remote is None

    def _writable(self) -> Remote:
        if self._remote is None:
            raise StorageError(OFFLINE_WRITE)
        self._check_writable()
        return self._remote

    # ------------------------------------------------------------ reading

    def sync(self) -> None:
        """Download the cases of every task that changed since the last sync.

        Always every sector (one read each), as a case can move between them.
        """
        if self._remote is None:
            if not any(self._cache.tasks(s) for s in self._taxonomy.sectors):
                raise StorageError("nothing is cached yet; run this once without --offline")
            return
        for name, tree in self._taxonomy.sectors.items():
            known, counts = self._cache.tasks(name), self._remote.change_counts(name)
            for subsector, branch in tree.subsectors.items():
                for task in branch.tasks:
                    key = f"{subsector}__{task}"
                    count = counts.get(key, 0)
                    before, newest = known.get(key, (None, None))
                    if before == count:
                        continue
                    cases, newest = self._remote.changed_since(name, subsector, task, newest)
                    self._cache.save_task(name, key, count, newest, cases)
        self._remote.save_usage()

    def query(self, sector: str | None = None, pool: str | None = None) -> list[StoredCase]:
        """Cases matching every given filter, ordered by id."""
        if sector is not None and sector not in self._taxonomy.sectors:
            raise StorageError(f"unknown sector {sector}")
        self.sync()
        return [c for c in self._cache.cases(sector) if pool in (None, c.tags.pool.value)]

    def get(self, ids: Collection[str]) -> dict[str, StoredCase]:
        """The cases that exist among these ids."""
        return {c.id: c for c in self.query() if c.id in set(ids)}

    def record_hashes(self) -> dict[str, str]:
        """Case id -> record hash."""
        return {c.id: c.record_hash for c in self.query()}

    # ------------------------------------------------------------ writing

    def upsert_many(self, cases: Sequence[StoredCase], seen: Mapping[str, str]) -> None:
        """Save cases (see the port)."""
        remote = self._writable()
        remote.upsert_many(cases, seen, located(self.query()))

    def write_summaries(self) -> None:
        """Recount the summaries kept beside the cases."""
        remote = self._writable()
        remote.write_summaries(located(self.query()))

    def put_documents(self, collection: str, documents: Mapping[str, Mapping[str, Any]]) -> None:
        """Replace small reference documents."""
        self._writable().put_documents(collection, documents)

    # ------------------------------------------------------------ packs

    def next_pack(self, name: str, today: date, cases: Sequence[StoredCase]) -> PackManifest:
        """What the next version of a pack would hold; saves nothing."""
        if self._remote is None:
            raise StorageError(OFFLINE_WRITE)
        return new_version(name, self._remote.latest_pack(name) + 1, today, cases)

    def save_pack(self, manifest: PackManifest) -> None:
        """Save a new pack version."""
        self._writable().save_pack(manifest)
        self._cache.save_pack(manifest)

    def load_pack(self, ref: str) -> TestPack:
        """The runnable pack behind shared:<name>@<version>, with exactly its case versions."""
        name, version = parse_ref(ref)
        manifest = self._cache.pack(name, version)
        if manifest is None:
            if self._remote is None:
                raise StorageError(f"{name}@{version} isn't cached; run once without --offline")
            manifest = self._remote.load_pack(name, version)
            self._cache.save_pack(manifest)
        now = {c.id: c for c in self.query()}
        versions: dict[str, StoredCase] = {}
        for entry in manifest.cases:
            case = self._cache.version(entry.id, entry.content_hash)
            if case is None and self._remote is not None and entry.id in now:
                at = located([now[entry.id]])[entry.id]
                case = self._remote.old_version(at, entry.content_hash)
                if case is not None:
                    self._cache.add_versions([case])
            if case is None:
                raise StorageError(f"{ref}: this version of {entry.id} can't be found")
            versions[entry.id] = case
        return to_pack(manifest, versions, now)

    # ------------------------------------------------------------ backup

    def everything(self) -> tuple[list[StoredCase], dict[str, dict[str, Any]]]:
        """All cases and other documents, checked against the number stored in Firestore."""
        if self._remote is None:
            raise StorageError("a backup needs Firestore; run it without --offline")
        cases = self.query()
        if len(cases) != self._remote.count_cases():  # e.g. a case deleted in the console
            self._cache.clear()
            cases = self.query()
            stored = self._remote.count_cases()
            if len(cases) != stored:
                raise StorageError(f"Firestore has {stored} cases but {len(cases)} were read")
        documents = self._remote.other_documents()
        self._remote.save_usage()
        return cases, documents

    def restore(
        self, cases: Sequence[StoredCase], documents: Mapping[str, Mapping[str, Any]]
    ) -> tuple[int, list[str]]:
        """Put back what is missing from Firestore; never overwrites (see create_missing)."""
        result = self._writable().create_missing(cases, documents)
        self.write_summaries()
        return result
