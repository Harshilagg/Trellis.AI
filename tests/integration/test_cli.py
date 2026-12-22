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
