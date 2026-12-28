"""`trellis evals <command>` and the old `trellis <command>` do the same thing."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from trellis_cli.main import app
from trellis_evals.cli.main import app as evals_app

runner = CliRunner()
COMMANDS = ["validate", "run", "report", "compare", "calibrate", "import"]
NEW_ONLY = {"regrade"}  # added after the rename, so it has no old name


def test_every_evals_command_is_covered() -> None:
    names = {c.name or getattr(c.callback, "__name__", "") for c in evals_app.registered_commands}
    assert names == set(COMMANDS) | NEW_ONLY


@pytest.mark.parametrize("command", COMMANDS)
def test_old_and_new_names_exist(command: str) -> None:
    for args in (["evals", command, "--help"], [command, "--help"]):
        assert runner.invoke(app, args).exit_code == 0, args


def test_old_name_gives_the_same_output_plus_a_deprecation_note(pack_path: Path) -> None:
    new = runner.invoke(app, ["evals", "validate", str(pack_path)])
    old = runner.invoke(app, ["validate", str(pack_path)])
    assert new.exit_code == old.exit_code == 0
    assert old.stdout == new.stdout
    assert "deprecated" in old.stderr and "deprecated" not in new.stderr


def test_help_lists_products_not_old_names() -> None:
    text = runner.invoke(app, ["--help"]).stdout
    assert "evals" in text and "data" in text and "calibrate" not in text
