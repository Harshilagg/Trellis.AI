"""One contract for every CaseRepository, plus Firestore's budget and safety rules."""

import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("google.cloud.firestore", reason="needs the firestore extra")

from tests.data.fake_firestore import FakeClient
from tests.data.test_verification import case
from trellis_data.config.yaml_taxonomy import FirestoreConfig
from trellis_data.domain.errors import ConflictError, StorageCapReached, StorageError
from trellis_data.domain.tags import CaseTags, Sector, StoredCase, Subsector, Taxonomy
from trellis_data.ports import CaseRepository
from trellis_data.storage.firestore_setup import (
    DatabaseFacts,
    check_credentials_file,
    rules_deny_all,
)
from trellis_data.storage.firestore_store import (
    FirestoreBudget,
    FirestoreStore,
    check_storable,
    to_document,
)
from trellis_data.storage.local_store import LocalJsonStore
from trellis_data.sync.migrate_layout import MigrateLayout
from trellis_data.sync.push_cases import PushCases

NOON = datetime(2026, 12, 28, 20, tzinfo=UTC)  # noon in US Pacific time


def config(reads: int = 1000, writes: int = 1000, deletes: int = 1000) -> FirestoreConfig:
    return FirestoreConfig(
        location="asia-south1", edition="STANDARD", max_reads_per_day=reads,
        max_writes_per_day=writes, max_deletes_per_day=deletes,
    )  # fmt: skip


CROPS = Subsector(title="Crops", tasks=["seeds", "prices"])
FARMING = Sector(version=1, sector="farming", title="Farming", subsectors={"crops": CROPS})
TREE = Taxonomy(sectors={"farming": FARMING})
SEEDS = "cases/farming/crops/seeds"
PRICES = "cases/farming/crops/prices"


def stored(cid: str, restricted: bool = False, task: str = "seeds", **changes: Any) -> StoredCase:
    tags = CaseTags(
        sector="farming", subsector="crops", task=task, language="en", source_id="rules",
        licence="own", review_status="unreviewed", pool="private_test", restricted=restricted,
    )  # fmt: skip
    return StoredCase(case=case(cid, public_sample_eligible=not restricted, **changes), tags=tags)


def firestore_store(client: FakeClient, **caps: int) -> FirestoreStore:
    return FirestoreStore(client, FirestoreBudget(client, config(**caps), lambda: NOON), TREE)


@pytest.fixture(params=["local", "firestore"])
def repo(request: pytest.FixtureRequest, tmp_path: Path) -> CaseRepository:
    return LocalJsonStore(tmp_path) if request.param == "local" else firestore_store(FakeClient())


def test_contract_round_trip(repo: CaseRepository) -> None:
    cases = [stored("c-2"), stored("c-1")]
    repo.upsert_many(cases, {})
    assert repo.get(["c-1", "nope"]) == {"c-1": cases[1]}
    assert [c.id for c in repo.query()] == ["c-1", "c-2"]
    assert repo.query(sector="farming", pool="private_test") == [cases[1], cases[0]]
    assert repo.query(pool="public") == []
    assert repo.record_hashes() == {c.id: c.record_hash for c in cases}


def test_contract_a_stale_edit_changes_nothing(repo: CaseRepository) -> None:
    first = stored("c-1")
    repo.upsert_many([first], {})
    seen = repo.record_hashes()
    second = stored("c-1", expected_answer="5 days")
    repo.upsert_many([second], seen)
    with pytest.raises(ConflictError):
        repo.upsert_many([stored("c-1", expected_answer="5 whole days"), stored("c-2")], seen)
    with pytest.raises(ConflictError):
        repo.upsert_many([first], {})  # claims to be new
    assert repo.query() == [second]


def test_an_edit_keeps_the_old_version() -> None:
    client = FakeClient()
    store = firestore_store(client)
    old, new = stored("c-1"), stored("c-1", expected_answer="5 days")
    store.upsert_many([old], {})
    store.upsert_many([new], store.record_hashes())
    kept = client.rows[f"{SEEDS}/items/c-1/revisions/{old.content_hash}"][0]
    assert kept["case"]["expected_answer"] == "Within 5 days."
    assert store.get(["c-1"]) == {"c-1": new}


def test_a_change_between_reading_and_saving_is_a_conflict() -> None:
    client = FakeClient()
    store, other = firestore_store(client), firestore_store(client)
    store.upsert_many([stored("c-1")], {})
    seen = store.record_hashes()
    theirs = stored("c-1", expected_answer="5 days, theirs")
    client.before_commit = [lambda: other.upsert_many([theirs], seen)]
    with pytest.raises(ConflictError):
        store.upsert_many([stored("c-1", expected_answer="5 days, mine")], seen)
    assert store.get(["c-1"])["c-1"] == theirs


def test_the_write_cap_is_shared_and_stops_before_writing() -> None:
    client = FakeClient()
    firestore_store(client, writes=5).upsert_many([stored("c-1"), stored("c-2")], {})
    assert client.rows["usage/2026-12-28"][0]["writes"] == client.writes == 3
    second_person = firestore_store(client, writes=5)
    with pytest.raises(StorageCapReached, match="writes"):
        second_person.upsert_many([stored("c-3"), stored("c-4"), stored("c-5")], {})
    assert client.writes == 3


def test_the_delete_cap_stops_the_whole_move() -> None:
    client = FakeClient()
    store = firestore_store(client, deletes=1)
    current = stored("c-1", expected_answer="5 days")
    store.upsert_many([stored("c-1")], {})
    store.upsert_many([current], store.record_hashes())
    with pytest.raises(StorageCapReached, match="deletes"):  # the case and one revision
        store.upsert_many(
            [stored("c-1", task="prices", expected_answer="5 days")], store.record_hashes()
        )
    assert store.query() == [current]


def test_reads_are_counted_and_capped() -> None:
    client = FakeClient()
    firestore_store(client).upsert_many([stored(f"c-{i}") for i in range(5)], {})
    used = client.rows["usage/2026-12-28"][0]["reads"]
    with pytest.raises(StorageCapReached, match="reads"):
        firestore_store(client, reads=used + 3).query()


def test_cases_live_in_their_taxonomy_folder() -> None:
    client = FakeClient()
    store = firestore_store(client)
    store.upsert_many([stored("c-1"), stored("c-2", task="prices")], {})
    assert {p for p in client.rows if "/items/" in p} == {
        f"{SEEDS}/items/c-1",
        f"{PRICES}/items/c-2",
    }
    with pytest.raises(StorageError, match=r"unknown task farming\.crops\.tractors"):
        store.upsert_many([stored("c-3"), stored("c-4", task="tractors")], {})
    assert not any("c-3" in p for p in client.rows)


def test_a_case_id_exists_once_across_folders() -> None:
    client = FakeClient()
    store = firestore_store(client)
    store.upsert_many([stored("c-1")], {})
    with pytest.raises(ConflictError):  # same id, new home, claims to be new
        store.upsert_many([stored("c-1", task="prices")], {})
    with pytest.raises(StorageError, match="used twice"):
        store.upsert_many([stored("c-2"), stored("c-2", task="prices")], {})
    client.rows[f"{PRICES}/items/c-1"] = client.rows[f"{SEEDS}/items/c-1"]
    with pytest.raises(StorageError, match="stored twice"):
        store.record_hashes()


def test_moving_a_case_takes_its_revisions_in_one_batch() -> None:
    client = FakeClient()
    store = firestore_store(client)
    first, second = stored("c-1"), stored("c-1", expected_answer="5 days")
    store.upsert_many([first], {})
    store.upsert_many([second], store.record_hashes())
    moved = stored("c-1", task="prices", expected_answer="5 days at most")
    seen = store.record_hashes()
    commits = client.commits
    store.upsert_many([moved], seen)
    assert client.commits == commits + 1
    assert {p for p in client.rows if "/items/" in p} == {
        f"{PRICES}/items/c-1",
        f"{PRICES}/items/c-1/revisions/{first.content_hash}",
        f"{PRICES}/items/c-1/revisions/{second.content_hash}",
    }
    assert store.query() == [moved]


def test_summaries_count_every_task_even_empty_ones() -> None:
    client = FakeClient()
    store = firestore_store(client)
    store.upsert_many([stored("c-1"), stored("c-2", restricted=True)], {})
    store.write_summaries()
    task = client.rows[SEEDS][0]
    assert (task["cases"], task["restricted"], task["status"]) == (2, 1, "active")
    assert task["by_pool"] == {"private_test": 2}
    assert task["by_review_status"] == {"unreviewed": 2}
    assert task["by_origin"] == {"trellis": 2}
    assert client.rows[PRICES][0]["cases"] == 0
    assert client.rows["cases/farming"][0]["subsectors"]["crops"]["cases"] == 2
    assert [c.id for c in store.query()] == ["c-1", "c-2"]  # summaries are not cases


def _old_layout(client: FakeClient, *cases: StoredCase) -> None:
    batch = client.batch()
    for c in cases:
        ref = client.document(f"cases/{c.id}")
        batch.set(ref, to_document(c))
        batch.set(ref.collection("revisions").document("old"), {"case": {"v": 1}})
    batch.commit(1)


def test_migration_copies_verifies_and_deletes() -> None:
    client = FakeClient()
    store = firestore_store(client)
    cases = [stored("c-1"), stored("c-2", task="prices")]
    _old_layout(client, *cases)
    migration = MigrateLayout(store)
    before = dict(client.rows)
    plan = migration.plan()
    assert (len(plan.flat), plan.already_moved, client.rows) == (2, 0, before)
    push = PushCases(store).plan(cases, {})
    assert (push.old_layout, push.unchanged) == (2, 2)
    with pytest.raises(StorageError, match="migrate-layout"):
        PushCases(store).apply(push)
    migration.apply()
    assert store.query() == cases
    assert store.flat_cases() == []
    assert f"{SEEDS}/items/c-1/revisions/old" in client.rows
    assert not any(p.startswith("cases/c-") for p in client.rows)
    migration.apply()  # nothing left to do


def test_migration_deletes_nothing_if_a_copy_differs() -> None:
    client = FakeClient()
    store = firestore_store(client)
    _old_layout(client, stored("c-1"), stored("c-2"))
    store.copy_flat()
    data, version = client.rows[f"{SEEDS}/items/c-2"]
    client.rows[f"{SEEDS}/items/c-2"] = ({**data, "case": {**data["case"], "domain": "x"}}, version)
    with pytest.raises(StorageError, match="nothing deleted"):
        store.delete_flat()
    assert len(store.flat_cases()) == 2
    client.rows.pop(f"{SEEDS}/items/c-2")
    store.copy_flat()  # a second run finishes an interrupted copy
    store.delete_flat()
    assert store.flat_cases() == []


def test_restricted_means_never_public_or_sold_with_short_quotes() -> None:
    store = firestore_store(FakeClient())
    secret = stored("c-9", restricted=True)
    store.upsert_many([secret], {})
    assert store.query(pool="private_test") == [secret]
    for pool in ("public", "for_sale"):
        with pytest.raises(ValueError, match="private_test"):
            CaseTags.model_validate({**secret.tags.model_dump(), "pool": pool})
    with pytest.raises(ValueError, match="public sample"):
        StoredCase(case=case("c-9"), tags=secret.tags)
    long = {"doc_id": "rules", "section_id": "1", "quotes": ["word " * 40, "word " * 40]}
    with pytest.raises(ValueError, match="short excerpt"):
        stored("c-9", restricted=True, source=long)
    stored("c-1", source=long)  # fine for an open source


def test_push_plans_without_writing_and_repeats_as_a_no_op() -> None:
    client = FakeClient()
    push = PushCases(firestore_store(client))
    documents = {"sources": {"rules": {"title": "Rules"}}}
    cases = [stored("c-1"), stored("c-2")]
    plan = push.plan(cases, documents)
    assert (len(plan.create), plan.max_writes, client.writes) == (2, 3, 0)
    push.apply(plan)
    assert client.rows["sources/rules"][0] == {"title": "Rules"}
    assert client.rows[SEEDS][0]["cases"] == 2
    again = push.plan([stored("c-1", expected_answer="5 days")], documents)
    assert (len(again.create), len(again.update), again.remote_only) == (0, 1, ["c-2"])
    assert push.plan(cases, {}).unchanged == 2


def test_documents_firestore_cannot_hold() -> None:
    check_storable("a", {"graders": [{"params": {"values": ["x"]}}]})
    with pytest.raises(StorageError, match="list inside a list"):
        check_storable("a", {"x": [["y"]]})
    with pytest.raises(StorageError, match="too large"):
        check_storable("a", {"x": "y" * 1_000_000})


def test_credentials_file_rules(tmp_path: Path) -> None:
    repo, outside = tmp_path / "repo", tmp_path / "secrets"
    repo.mkdir()
    outside.mkdir()
    key = outside / "key.json"
    key.write_text("{}")
    key.chmod(0o600)
    assert check_credentials_file(key, repo) == key.resolve()
    (repo / "key.json").write_text("{}")
    os.symlink(repo / "key.json", outside / "link-in")
    os.symlink(key, repo / "link-out")
    refuse: Callable[[Path | None, str], None] = lambda p, m: _refused(p, repo, m)  # noqa: E731
    refuse(None, "set TRELLIS")
    refuse(outside / "gone.json", "does not exist")
    for inside in (repo / "key.json", outside / "link-in", repo / "link-out"):
        refuse(inside, "inside the repo")
    key.chmod(0o644)
    refuse(key, "chmod 600")


def _refused(path: Path | None, repo: Path, message: str) -> None:
    with pytest.raises(StorageError, match=message):
        check_credentials_file(path, repo)


def test_database_checks() -> None:
    good = DatabaseFacts("asia-south1", "STANDARD", True, True)
    assert good.problems(config()) == [] == good.unknown()
    bad = DatabaseFacts("nam5", "ENTERPRISE", False, False)
    assert len(bad.problems(config())) == 4
    unsure = DatabaseFacts(None, None, None, None)
    assert len(unsure.unknown()) == 3
    assert unsure.problems(config()) == ["the access rules could not be confirmed as deny-all"]


def test_rules_reader() -> None:
    shipped = Path(__file__).parents[2] / "firebase" / "firestore.rules"
    assert rules_deny_all(shipped.read_text("utf-8"))
    assert not rules_deny_all(
        "// allow read: if false;\nallow read, write: if request.time < timestamp.date(2027,1,27);"
    )
    assert not rules_deny_all("allow read: if false; allow write;")
