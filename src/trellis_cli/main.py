"""Entry point for the `trellis` command: evals commands plus the `data` sub-app."""

from __future__ import annotations

from trellis_cli.grading import EvalsCaseGrader
from trellis_cli.judging import judging_grader
from trellis_data.cli import app as data_app
from trellis_data.cli import set_case_grader, set_grader_names, set_judging_grader
from trellis_evals.adapters.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_evals.cli.main import app

set_grader_names(frozenset([name for name, _ in BUILTIN_GRADERS] + [LLM_JUDGE]))
set_case_grader(EvalsCaseGrader())
set_judging_grader(judging_grader)
app.add_typer(data_app, name="data")

__all__ = ["app"]
