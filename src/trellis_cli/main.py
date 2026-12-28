"""Entry point for the `trellis` command: one sub-app per product."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer

from trellis_cli.app_commands import app as client_app
from trellis_cli.grading import EvalsCaseGrader
from trellis_cli.judging import judging_grader
from trellis_core.config.logs import configure_logging
from trellis_core.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_core.storage.pack_sources import register_pack_source
from trellis_data.cli import app as data_app
from trellis_data.cli import set_case_grader, set_grader_names, set_judging_grader
from trellis_data.container import DataContainer, DataPaths
from trellis_data.packs.shared_pack import SCHEME
from trellis_evals.cli.main import app as evals_app

set_grader_names(frozenset([name for name, _ in BUILTIN_GRADERS] + [LLM_JUDGE]))
set_case_grader(EvalsCaseGrader())
set_judging_grader(judging_grader)
register_pack_source(
    SCHEME, lambda ref: DataContainer(DataPaths(Path.cwd())).shared_store().load_pack(ref)
)

app = typer.Typer(
    help="Trellis: evaluation data, model and agent evals, and AI security testing.",
    no_args_is_help=True,
)
app.add_typer(evals_app, name="evals")
app.add_typer(data_app, name="data")
app.add_typer(client_app, name="app")


@app.callback()
def main(
    offline: Annotated[
        bool, typer.Option("--offline", help="Read cases from the local cache only.")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    log_json: Annotated[bool, typer.Option("--log-json", help="Logs as JSON lines.")] = False,
) -> None:
    """Configure logging for every command."""
    configure_logging(os.environ, verbose, log_json)
    if offline:
        os.environ["TRELLIS_OFFLINE"] = "1"


__all__ = ["app"]
