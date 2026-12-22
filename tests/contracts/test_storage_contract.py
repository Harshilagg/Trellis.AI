"""Liskov contract for storage ports: Cache, PackRepository, ResultStore, LabelSource."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.factories import make_case, make_result
from trellis_evals.adapters.storage.csv_label_reader import CsvLabelSource
from trellis_evals.adapters.storage.jsonl_pack_repository import JsonlPackRepository
from trellis_evals.adapters.storage.jsonl_result_store import JsonlResultStore
from trellis_evals.adapters.storage.sqlite_cache import SqliteCache
from trellis_evals.domain.models import GradeResult, TestPack
from trellis_evals.domain.ports import Cache, LabelSource, PackRepository, ResultStore
from trellis_evals.domain.reports import RunManifest


def test_cache_contract(tmp_path: Path) -> None:
    caches: list[Cache] = [SqliteCache(tmp_path / "c.db")]
    for cache in caches:
        assert isinstance(cache, Cache)
        assert cache.get("missing") is None
        cache.put("k", GradeResult.fail("no"))
        cache.put("k", GradeResult.ok("yes"))
        assert cache.get("k") == GradeResult.ok("yes")


def test_pack_repository_contract(tmp_path: Path) -> None:
    repos: list[PackRepository] = [JsonlPackRepository()]
    pack = TestPack(name="pack", cases=[make_case("x")])
    for repo in repos:
        assert isinstance(repo, PackRepository)
        ref = str(tmp_path / "pack.jsonl")
        repo.save(pack, ref)
        assert repo.load(ref) == pack


@pytest.mark.parametrize("store_cls", [JsonlResultStore])
def test_result_store_contract(tmp_path: Path, store_cls: type[JsonlResultStore]) -> None:
    store: ResultStore = store_cls(tmp_path)
    assert isinstance(store, ResultStore)
    manifest = RunManifest(
        run_id="r",
        pack_name="p",
        pack_ref="p",
        targets=["t"],
        repeats=1,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    store.create_run(manifest)
    assert store.load_results("r") == []
    results = [make_result("a"), make_result("b", passed=False)]
    for result in results:
        store.append("r", result)
    assert store.load_results("r") == results
    store.write_artifact("r", "x.txt", "hello")


def test_label_source_contract(tmp_path: Path) -> None:
    path = tmp_path / "l.csv"
    path.write_text("case_id,target,repeat,passed\na,t,1,true\n", "utf-8")
    sources: list[LabelSource] = [CsvLabelSource()]
    for source in sources:
        assert isinstance(source, LabelSource)
        assert source.load(str(path))[0].repeat == 1
