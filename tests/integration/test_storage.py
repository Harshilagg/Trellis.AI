from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.factories import make_case, make_result
from trellis_evals.adapters.storage.csv_label_reader import CsvLabelSource
from trellis_evals.adapters.storage.jsonl_pack_repository import JsonlPackRepository
from trellis_evals.adapters.storage.jsonl_result_store import RESULTS_FILE, JsonlResultStore
from trellis_evals.adapters.storage.sqlite_cache import SqliteCache
from trellis_evals.domain.errors import ConfigError, PackValidationError, RunNotFoundError
from trellis_evals.domain.models import GradeResult, TestPack
from trellis_evals.domain.reports import RunManifest


def test_pack_roundtrip_keeps_unicode(tmp_path: Path) -> None:
    repo = JsonlPackRepository()
    pack = TestPack(name="p", cases=[make_case("a", input="नमस्ते"), make_case("b")])
    ref = str(tmp_path / "p.jsonl")
    repo.save(pack, ref)
    assert "नमस्ते" in Path(ref).read_text("utf-8")
    assert repo.load(ref) == pack


def test_pack_errors_report_line_numbers(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"id": "a"}\nnot json\n', "utf-8")
    with pytest.raises(PackValidationError, match=r"line 1.*line 2"):
        JsonlPackRepository().load(str(path))


def test_result_store_append_and_tolerate_truncation(tmp_path: Path) -> None:
    store = JsonlResultStore(tmp_path)
    manifest = RunManifest(
        run_id="r1",
        pack_name="p",
        pack_ref="p.jsonl",
        targets=["t"],
        repeats=1,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    store.create_run(manifest)
    store.append("r1", make_result("a"))
    with (tmp_path / "r1" / RESULTS_FILE).open("a") as handle:
        handle.write('{"case_id": "b", "trunc')
    assert [r.case_id for r in store.load_results("r1")] == ["a"]
    assert store.load_manifest("r1") == manifest
    with pytest.raises(RunNotFoundError):
        store.load_manifest("missing")


def test_sqlite_cache_persists(tmp_path: Path) -> None:
    path = tmp_path / "cache.db"
    cache = SqliteCache(path)
    cache.put("k", GradeResult.ok("fine"))
    cache.close()
    assert SqliteCache(path).get("k") == GradeResult.ok("fine")
    assert SqliteCache(path).get("other") is None


def test_csv_labels(tmp_path: Path) -> None:
    path = tmp_path / "labels.csv"
    path.write_text("case_id,target,passed\na,t,pass\nb,t,0\n", "utf-8")
    labels = CsvLabelSource().load(str(path))
    assert [(lbl.case_id, lbl.passed) for lbl in labels] == [("a", True), ("b", False)]
    path.write_text("case_id,target,passed\na,t,maybe\n", "utf-8")
    with pytest.raises(ConfigError, match="line 2"):
        CsvLabelSource().load(str(path))
