"""Entry point for the `trellis` command: one sub-app per product."""

from __future__ import annotations

import os
from typing import Annotated

import typer

from trellis_cli.grading import EvalsCaseGrader
from trellis_cli.judging import judging_grader
from trellis_core.config.logs import configure_logging
from trellis_core.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_data.cli import app as data_app
from trellis_data.cli import set_case_grader, set_grader_names, set_judging_grader
from trellis_evals.cli.main import app as evals_app

set_grader_names(frozenset([name for name, _ in BUILTIN_GRADERS] + [LLM_JUDGE]))
set_case_grader(EvalsCaseGrader())
set_judging_grader(judging_grader)

app = typer.Typer(
    help="Trellis: evaluation data, model and agent evals, and AI security testing.",
    no_args_is_help=True,
)
app.add_typer(evals_app, name="evals")
app.add_typer(data_app, name="data")


@app.callback()
def main(
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    log_json: Annotated[bool, typer.Option("--log-json", help="Logs as JSON lines.")] = False,
) -> None:
    """Configure logging for every command."""
    configure_logging(os.environ, verbose, log_json)


def _add_old_command_names() -> None:
    """`trellis run` etc. still work in 0.2, hidden and marked deprecated; removed in 0.3."""
    for command in evals_app.registered_commands:
        callback = command.callback
        if callback is not None:
            name = command.name or callback.__name__
            app.command(name, hidden=True, deprecated=True)(callback)


_add_old_command_names()

__all__ = ["app"]
