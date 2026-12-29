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


def test_the_example_settings_may_hold_only_empty_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert check.problem(".env.example") is None  # the one in the repo
    monkeypatch.chdir(tmp_path)
    file = tmp_path / ".env.example"
    file.write_text("# Copy it: uv run --env-file=.env\nGROQ_API_KEY=\n\nHF_TOKEN=\n")
    assert check.problem(".env.example") is None
    for line in ("GROQ_API_KEY=x", "HF_TOKEN= secret", "export A='b'"):
        file.write_text(f"FIRST=\n{line}\nLAST=\n")
        assert "filled in" in check.problem(".env.example"), line
    for path in (".env", ".env.local", "docker/.env.example.pdf"):
        assert check.problem(path), path
