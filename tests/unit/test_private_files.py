"""The commit check refuses credentials and private data, and allows the public packs."""

import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).parents[2] / "tools" / "check_private_files.py"
spec = importlib.util.spec_from_file_location("check_private_files", PATH)
assert spec and spec.loader
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


@pytest.mark.parametrize(
    "path",
    ["data/interim/bfsi/drafts.jsonl", "packs/bfsi_v1.jsonl", ".env", "x/review.csv", "a.pdf"],
)
def test_private_paths_are_refused(path: str) -> None:
    assert check.problem(path)


@pytest.mark.parametrize(
    "path", ["packs/bfsi_india_v0_public_sample.jsonl", "packs/imported/x_25.jsonl", "src/a.py"]
)
def test_public_paths_are_allowed(path: str) -> None:
    assert check.problem(path) is None


def test_a_service_account_file_is_refused_whatever_its_name(tmp_path: Path) -> None:
    file = tmp_path / "harmless.json"
    head = "-----BEGIN " + "PRIVATE KEY-----"
    file.write_text('{"private_key": "' + head + "\\n" + "A" * 40 + '"}')
    assert "key" in check.problem(str(file))
