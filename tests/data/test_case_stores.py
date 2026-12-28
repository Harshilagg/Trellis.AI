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
from trellis_data.domain.tags import CaseTags, StoredCase
from trellis_data.ports import CaseRepository
from trellis_data.storage.firestore_setup import (
    DatabaseFacts,
    check_credentials_file,
    rules_deny_all,
)
from trellis_data.storage.firestore_store import FirestoreBudget, FirestoreStore, check_storable
from trellis_data.storage.local_store import LocalJsonStore
from trellis_data.sync.push_cases import PushCases

NOON = datetime(2026, 12, 28, 20, tzinfo=UTC)  # noon in US Pacific time


def config(reads: int = 1000, writes: int = 1000) -> FirestoreConfig:
    return FirestoreConfig(
        location="asia-south1", edition="STANDARD", max_reads_per_day=reads,
        max_writes_per_day=writes, max_deletes_per_day=1,
    )  # fmt: skip


def stored(cid: str, restricted: bool = False, **changes: Any) -> StoredCase:
    tags = CaseTags(
        sector="farming", subsector="crops", task="seeds", language="en", source_id="rules",
        licence="own", review_status="unreviewed", pool="private_test", restricted=restricted,
    )  # fmt: skip
    return StoredCase(case=case(cid, public_sample_eligible=not restricted, **changes), tags=tags)


def firestore_store(client: FakeClient, **caps: int) -> FirestoreStore:
    return FirestoreStore(client, FirestoreBudget(client, config(**caps), lambda: NOON))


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
    kept = client.rows[f"cases/c-1/revisions/{old.content_hash}"][0]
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


def test_reads_are_counted_and_capped() -> None:
    client = FakeClient()
    firestore_store(client).upsert_many([stored(f"c-{i}") for i in range(5)], {})
    used = client.rows["usage/2026-12-28"][0]["reads"]
    with pytest.raises(StorageCapReached, match="reads"):
        firestore_store(client, reads=used + 3).query()


def test_restricted_cases_are_never_uploaded(tmp_path: Path) -> None:
    client = FakeClient()
    store, local = firestore_store(client), LocalJsonStore(tmp_path / "restricted")
    with pytest.raises(StorageError, match="restricted"):
        store.upsert_many([stored("c-1"), stored("c-9", restricted=True)], {})
    assert client.writes == 0
    push = PushCases(store, local)
    push.apply(push.plan([stored("c-1"), stored("c-9", restricted=True)], {}))
    assert list(store.record_hashes()) == ["c-1"]
    assert list(local.record_hashes()) == ["c-9"]
    assert (tmp_path / "restricted" / "cases.jsonl").stat().st_mode & 0o077 == 0


def test_push_plans_without_writing_and_repeats_as_a_no_op(tmp_path: Path) -> None:
    client = FakeClient()
    push = PushCases(firestore_store(client), LocalJsonStore(tmp_path))
    documents = {"sources": {"rules": {"title": "Rules"}}}
    cases = [stored("c-1"), stored("c-2")]
    plan = push.plan(cases, documents)
    assert (len(plan.create), plan.max_writes, client.writes) == (2, 3, 0)
    push.apply(plan)
    assert client.rows["sources/rules"][0] == {"title": "Rules"}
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
