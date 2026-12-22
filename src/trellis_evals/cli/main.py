"""Trellis CLI. Thin by design: parse arguments -> call a use case -> print the result."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer

from trellis_evals.application.run_evaluation import RunRequest
from trellis_evals.cli.console import RichProgress, console, err_console, summary_table
from trellis_evals.config import load_config
from trellis_evals.container import Container
from trellis_evals.domain.errors import TrellisError

app = typer.Typer(help="Trellis Evals: test AI systems used in Indian BFSI.", no_args_is_help=True)

EXIT_FAILURE = 1  # regression found / pack invalid
EXIT_ERROR = 2  # bad config, missing files, etc.

ConfigOpt = Annotated[Path | None, typer.Option("--config", "-c", help="Path to config.yaml.")]
T = TypeVar("T")


def handle_errors(func: Callable[..., T]) -> Callable[..., T]:
    """Turn TrellisErrors into a red message and exit code 2 instead of a traceback."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> T:
        try:
            return func(*args, **kwargs)
        except TrellisError as exc:
            err_console.print(f"[bold red]Error:[/] {exc}")
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine from a sync typer command."""
    return asyncio.run(coro)


def split_run_dir(run_dir: Path) -> tuple[Path, str]:
    """runs/2026...-pack -> (runs, '2026...-pack')."""
    resolved = run_dir.resolve()
    return resolved.parent, resolved.name


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    """Configure logging for every command."""
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )


@app.command()
@handle_errors
def validate(pack: Path, config: ConfigOpt = None) -> None:
    """Check a pack's schema, ids and grader specs without running anything."""

    async def go() -> None:
        async with Container(load_config(config), no_judge=True) as container:
            report = container.validate_pack().execute(str(pack))
        if report.ok and report.pack is not None:
            console.print(f"[green]✓[/] {pack}: {len(report.pack.cases)} cases, all valid")
            return
        for problem in report.problems:
            err_console.print(f"[red]✗[/] {problem}")
        raise typer.Exit(EXIT_FAILURE)

    run_async(go())


@app.command()
@handle_errors
def run(
    pack: Annotated[Path | None, typer.Option(help="Pack to run (JSONL).")] = None,
    target: Annotated[list[str] | None, typer.Option(help="Target name; repeatable.")] = None,
    repeats: Annotated[int, typer.Option(min=1, help="Runs per case, for consistency.")] = 1,
    resume: Annotated[bool, typer.Option(help="Continue the run in --run-dir.")] = False,
    run_dir: Annotated[
        Path | None, typer.Option(help="Run directory (required for --resume).")
    ] = None,
    concurrency: Annotated[int | None, typer.Option(min=1)] = None,
    no_judge: Annotated[bool, typer.Option("--no-judge", help="Skip llm_judge graders.")] = False,
    config: ConfigOpt = None,
) -> None:
    """Run a pack against one or more targets, then write all reports."""
    if not resume and (pack is None or not target):
        raise typer.BadParameter("--pack and at least one --target are required")
    if resume and run_dir is None:
        raise typer.BadParameter("--resume needs --run-dir")
    base_dir, run_id = split_run_dir(run_dir) if run_dir else (None, None)
    request = RunRequest(
        pack_ref=str(pack or ""),
        target_names=tuple(target or ()),
        repeats=repeats,
        run_id=run_id,
        resume=resume,
    )

    async def go() -> None:
        async with Container(load_config(config), no_judge=no_judge) as container:
            with RichProgress() as progress:
                outcome = await container.run_evaluation(base_dir, concurrency).execute(
                    request, progress
                )
            container.generate_report(base_dir).execute(outcome.manifest.run_id)
            out = container.result_store(base_dir).run_dir(outcome.manifest.run_id)
        console.print(summary_table(outcome.summary))
        console.print(f"Reports: [bold]{out}/report.html[/] (also report.md, summary.json)")

    run_async(go())


@app.command()
@handle_errors
def report(run_dir: Path, config: ConfigOpt = None) -> None:
    """Re-render summary.json, report.md and report.html for an existing run."""
    base_dir, run_id = split_run_dir(run_dir)

    async def go() -> None:
        async with Container(load_config(config), no_judge=True) as container:
            written = container.generate_report(base_dir).execute(run_id)
            console.print(summary_table(container.generate_report(base_dir).build(run_id).summary))
        console.print(f"Wrote {', '.join(written)} to {run_dir}")

    run_async(go())


if __name__ == "__main__":  # pragma: no cover
    app()
