"""The cached shared store: syncing, offline mode, packs, backups and edits."""

import gzip
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("google.cloud.firestore", reason="needs the firestore extra")

from tests.data.fake_firestore import FakeClient
from tests.data.test_case_stores import PRICES, SEEDS, TREE, firestore_store, stored
from trellis_data.domain.errors import ConflictError, StorageError
from trellis_data.domain.models import ReviewStatus
from trellis_data.domain.tags import CaseTags, StoredCase, with_case
from trellis_data.storage.backup import is_due, read_backup, restore_to_folder, write_backup
from trellis_data.storage.cached_store import CachedCases
from trellis_data.storage.case_cache import CaseCache
from trellis_data.storage.jsonl_store import read_checkout, write_checkout
from trellis_data.storage.local_store import LocalJsonStore
from trellis_data.storage.shared_cases import Drafts, MemoryCases, SharedCases

NOW = datetime(2026, 12, 28, tzinfo=UTC)


def cached(client: FakeClient, folder: Path) -> CachedCases:
    return CachedCases(CaseCache(folder), firestore_store(client), TREE)


def offline(folder: Path) -> CachedCases:
    return CachedCases(CaseCache(folder), None, TREE)


def tagged(cid: str, **tags: object) -> StoredCase:
    base = stored(cid)
    return StoredCase(case=base.case, tags=CaseTags(**{**base.tags.model_dump(), **tags}))


def save(store: CachedCases, *cases: StoredCase) -> None:
    store.upsert_many(cases, store.record_hashes())


def test_only_changed_tasks_are_downloaded(tmp_path: Path) -> None:
    client = FakeClient()
    save(cached(client, tmp_path / "a"), *(stored(f"c-{i}") for i in range(20)))
    mine = cached(client, tmp_path / "b")
    assert len(mine.query()) == 20
    before = client.reads
    assert len(mine.query()) == 20
    assert client.reads - before <= 2  # the change counter, not the cases

    save(cached(client, tmp_path / "a"), stored("c-3", expected_answer="5 days"))
    before = client.reads
    changed = mine.get(["c-3"])["c-3"]
    assert changed.case.expected_answer == "5 days"
    assert client.reads - before <= 4


def test_a_moved_case_is_not_doubled(tmp_path: Path) -> None:
    client = FakeClient()
    mine, theirs = cached(client, tmp_path / "a"), cached(client, tmp_path / "b")
    save(mine, stored("c-1"))
    theirs.sync()
    save(mine, stored("c-1", task="prices"))
    assert [c.tags.task for c in theirs.query()] == ["prices"]


def test_offline_reads_the_cache_and_refuses_changes(tmp_path: Path) -> None:
    with pytest.raises(StorageError, match="nothing is cached"):
        offline(tmp_path).query()
    save(cached(FakeClient(), tmp_path), stored("c-1"))
    cached_client = offline(tmp_path)
    with pytest.raises(StorageError, match="offline"):
        cached_client.upsert_many([stored("c-2")], {})


def test_offline_after_a_sync(tmp_path: Path) -> None:
    online = cached(FakeClient(), tmp_path)
    save(online, stored("c-1"))
    online.sync()
    assert offline(tmp_path).query() == [stored("c-1")]


def test_an_unsafe_database_is_never_written_to(tmp_path: Path) -> None:
    client = FakeClient()

    def unsafe() -> None:
        raise StorageError("rules are open")

    store = CachedCases(CaseCache(tmp_path), firestore_store(client), TREE, unsafe)
    with pytest.raises(StorageError, match="rules are open"):
        store.upsert_many([stored("c-1")], {})
    assert not any("items" in path for path in client.rows)


def test_review_changes_are_saved_with_matching_tags(tmp_path: Path) -> None:
    client = FakeClient()
    repo = cached(client, tmp_path)
    save(repo, stored("c-1"), stored("c-2"))
    cases = SharedCases(repo)
    first, second = cases.load("farming")
    cases.save(
        "farming", [first.model_copy(update={"review_status": ReviewStatus.ACCEPTED}), second]
    )
    tags = repo.get(["c-1"])["c-1"].tags
    assert (tags.review_status, tags.reviewer_type) == (ReviewStatus.ACCEPTED, "human")
    assert client.rows[SEEDS][0]["by_review_status"] == {"accepted": 1, "unreviewed": 1}
    with pytest.raises(StorageError, match="new cases need a home"):
        cases.save("farming", [stored("c-9").case])


def test_two_people_editing_one_case_is_a_conflict(tmp_path: Path) -> None:
    client = FakeClient()
    save(cached(client, tmp_path / "a"), stored("c-1"))
    mine = SharedCases(cached(client, tmp_path / "a"))
    theirs = SharedCases(cached(client, tmp_path / "b"))
    [a], [b] = mine.load("farming"), theirs.load("farming")
    mine.save("farming", [a.model_copy(update={"review_note": "mine"})])
    with pytest.raises(ConflictError):
        theirs.save("farming", [b.model_copy(update={"review_note": "theirs"})])


def test_scoring_leaves_out_reference_for_sale_rejected_and_external(tmp_path: Path) -> None:
    repo = cached(FakeClient(), tmp_path)
    save(
        repo,
        stored("c-1"),
        tagged("c-2", use="reference"),
        tagged("c-3", pool="for_sale"),
        tagged("c-4", origin="external"),
    )
    assert [c.id for c in SharedCases(repo, scoring_only=True).load("farming")] == ["c-1"]
    assert [c.id for c in SharedCases(repo).load("farming")] == ["c-1", "c-2", "c-3"]


def test_drafts_are_read_by_topic_and_never_with_scored_cases(tmp_path: Path) -> None:
    repo = cached(FakeClient(), tmp_path)
    draft = with_case(
        stored("c-2"), stored("c-2").case.model_copy(update={"review_status": ReviewStatus.DRAFT})
    )
    save(repo, stored("c-1"), draft)
    assert [c.id for c in Drafts(repo, ["crops"]).load("farming")] == ["c-2"]
    assert Drafts(repo, ["dairy"]).load("farming") == []
    assert [c.id for c in SharedCases(repo, scoring_only=True).load("farming")] == ["c-1"]
    with pytest.raises(StorageError):
        Drafts(repo, ["crops"]).save("farming", [])


def test_a_pack_keeps_its_case_versions(tmp_path: Path) -> None:
    client = FakeClient()
    repo = cached(client, tmp_path / "a")
    save(repo, stored("c-1"), tagged("c-2", use="reference"))
    manifest = repo.next_pack("seeds", date(2026, 12, 28), repo.query())
    assert [e.id for e in manifest.cases] == ["c-1"]
    repo.save_pack(manifest)
    save(repo, stored("c-1", expected_answer="5 days"))
    with pytest.raises(ConflictError):
        repo.save_pack(manifest)  # versions are never replaced
    assert repo.next_pack("seeds", date(2026, 12, 29), repo.query()).version == 2

    fresh = cached(client, tmp_path / "b")  # never saw the old version
    [case] = fresh.load_pack("shared:seeds@1").cases
    assert case.metadata["expected_answer"] == "Within 5 days."
    fresh.sync()
    assert offline(tmp_path / "b").load_pack("shared:seeds@1").cases == [case]
    with pytest.raises(StorageError, match="@<version>"):
        fresh.load_pack("shared:seeds")

    save(repo, tagged("c-1", pool="for_sale"))
    with pytest.raises(StorageError, match="for_sale"):
        fresh.load_pack("shared:seeds@1")


def _filled(client: FakeClient, folder: Path) -> CachedCases:
    repo = cached(client, folder)
    save(repo, stored("c-1"), stored("c-2", task="prices"))
    save(repo, stored("c-1", expected_answer="5 days"))
    repo.save_pack(repo.next_pack("seeds", date(2026, 12, 28), repo.query()))
    repo.put_documents("sources", {"rules": {"title": "Rules"}})
    return repo


def test_backup_restores_into_a_folder_and_an_empty_database(tmp_path: Path) -> None:
    client = FakeClient()
    cases, documents = _filled(client, tmp_path / "a").everything()
    path = write_backup(tmp_path / "backups", cases, documents, NOW)
    assert path.stat().st_mode & 0o077 == 0
    assert read_backup(path) == (cases, documents)

    restore_to_folder(path, tmp_path / "out")
    assert LocalJsonStore(tmp_path / "out").query() == cases
    with pytest.raises(StorageError, match="not empty"):
        restore_to_folder(path, tmp_path / "out")

    empty = FakeClient()
    created, differ = cached(empty, tmp_path / "b").restore(cases, documents)
    assert created == len(cases) + len(documents) and differ == []
    assert cached(empty, tmp_path / "c").everything() == (cases, documents)


def test_restore_overwrites_nothing(tmp_path: Path) -> None:
    client = FakeClient()
    repo = _filled(client, tmp_path / "a")
    cases, documents = repo.everything()
    newer = stored("c-2", task="prices", expected_answer="5 days")
    save(repo, newer)
    created, differ = repo.restore(cases, documents)
    assert (created, differ) == (0, ["c-2"])
    assert repo.get(["c-2"])["c-2"] == newer


def test_a_damaged_backup_is_refused(tmp_path: Path) -> None:
    path = write_backup(tmp_path, [stored("c-1"), stored("c-2")], {}, NOW)
    lines = gzip.decompress(path.read_bytes()).splitlines(keepends=True)
    path.write_bytes(gzip.compress(b"".join(lines[:-1])))
    with pytest.raises(StorageError, match="incomplete"):
        read_backup(path)
    path.write_bytes(path.read_bytes()[:-20])
    with pytest.raises(StorageError, match="not a readable backup"):
        read_backup(path)


def test_backups_are_due_after_a_week(tmp_path: Path) -> None:
    assert is_due(tmp_path, NOW)
    write_backup(tmp_path, [stored("c-1")], {}, NOW)
    assert not is_due(tmp_path, NOW + timedelta(days=6))
    assert is_due(tmp_path, NOW + timedelta(days=7))


def test_a_case_deleted_elsewhere_leaves_the_backup(tmp_path: Path) -> None:
    client = FakeClient()
    repo = cached(client, tmp_path)
    save(repo, stored("c-1"), stored("c-2", task="prices"))
    repo.sync()
    del client.rows[f"{PRICES}/items/c-2"]
    assert [c.id for c in repo.everything()[0]] == ["c-1"]


def test_checkout_round_trip(tmp_path: Path) -> None:
    case = stored("c-1")
    write_checkout(tmp_path / "edits.jsonl", [case])
    [edit] = read_checkout(tmp_path / "edits.jsonl")
    assert (edit.base, edit.case) == (case.record_hash, case.case)
    assert MemoryCases([edit.case]).load(case.case.domain) == [case.case]
