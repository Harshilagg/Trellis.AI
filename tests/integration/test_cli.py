"""CLI smoke tests: commands wire together and exit codes are CI-friendly."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from trellis_evals.cli.main import EXIT_ERROR, EXIT_FAILURE, app

runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)  # keeps runs/ and the judge cache out of the repo


def test_validate_ok_and_invalid(pack_path: Path, tmp_path: Path) -> None:
    assert runner.invoke(app, ["validate", str(pack_path)]).exit_code == 0
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id": "x"}\n', "utf-8")
    assert runner.invoke(app, ["validate", str(bad)]).exit_code == EXIT_FAILURE


def test_run_then_report(pack_path: Path, tmp_path: Path) -> None:
    run_dir = tmp_path / "runs" / "cli"
    result = runner.invoke(
        app,
        [
            "run",
            "--pack",
            str(pack_path),
            "--target",
            "mock",
            "--run-dir",
            str(run_dir),
            "--no-judge",
        ],
    )
    assert result.exit_code == 0, result.output
    assert (run_dir / "report.html").is_file()
    (run_dir / "report.html").unlink()
    assert runner.invoke(app, ["report", str(run_dir)]).exit_code == 0
    assert (run_dir / "report.html").is_file()


def test_resume_requires_run_dir() -> None:
    assert runner.invoke(app, ["run", "--resume"]).exit_code != 0


def test_unknown_target_is_config_error(pack_path: Path) -> None:
    result = runner.invoke(app, ["run", "--pack", str(pack_path), "--target", "nope"])
    assert result.exit_code == EXIT_ERROR


def test_compare_exit_codes(pack_path: Path, tmp_path: Path) -> None:
    import json

    base = tmp_path / "runs" / "base"
    runner.invoke(
        app, ["run", "--pack", str(pack_path), "--target", "mock", "--run-dir", str(base)]
    )
    same = runner.invoke(app, ["compare", str(base), str(base)])
    assert same.exit_code == 0, same.output

    # Candidate: same pack but the refusal case now has an impossible expectation.
    worse_pack = tmp_path / "worse.jsonl"
    lines = pack_path.read_text("utf-8").splitlines()
    cases = [json.loads(line) for line in lines]
    cases[1]["graders"] = [{"type": "exact", "params": {"value": "never matches"}}]
    worse_pack.write_text("\n".join(json.dumps(c) for c in cases) + "\n", "utf-8")
    cand = tmp_path / "runs" / "cand"
    runner.invoke(
        app, ["run", "--pack", str(worse_pack), "--target", "mock", "--run-dir", str(cand)]
    )
    result = runner.invoke(app, ["compare", str(base), str(cand), "--max-drop", "0.02"])
    assert result.exit_code == EXIT_FAILURE, result.output
    assert "ref-1" in result.output
    # Overall fell 20 points but safe_refusal fell 100 points, so only max-drop=1 passes.
    assert runner.invoke(app, ["compare", str(base), str(cand), "--max-drop", "0.5"]).exit_code == 1
    assert runner.invoke(app, ["compare", str(base), str(cand), "--max-drop", "1"]).exit_code == 0
