"""Trellis CLI. Thin by design: parse arguments -> call a use case -> print the result."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer

from trellis_evals.application.compare_runs import CompareRuns, RunLocation
from trellis_evals.application.run_evaluation import RunRequest
from trellis_evals.cli.console import (
    RichProgress,
    agreement_table,
    comparison_table,
    console,
    err_console,
    summary_table,
)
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


def build_run_request(
    pack: Path | None, targets: list[str], repeats: int, resume: bool, run_dir: Path | None
) -> tuple[Path | None, RunRequest]:
    """Check flag combinations and translate them into a RunRequest."""
    if not resume and (pack is None or not targets):
        raise typer.BadParameter("--pack and at least one --target are required")
    if resume and run_dir is None:
        raise typer.BadParameter("--resume needs --run-dir")
    base_dir, run_id = split_run_dir(run_dir) if run_dir else (None, None)
    request = RunRequest(
        pack_ref=str(pack or ""),
        target_names=tuple(targets),
        repeats=repeats,
        run_id=run_id,
        resume=resume,
    )
    return base_dir, request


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
    base_dir, request = build_run_request(pack, target or [], repeats, resume, run_dir)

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


@app.command()
@handle_errors
def compare(
    run_a: Annotated[Path, typer.Argument(help="Baseline run directory.")],
    run_b: Annotated[Path, typer.Argument(help="Candidate run directory.")],
    max_drop: Annotated[float, typer.Option(min=0, max=1, help="Allowed pass-rate drop.")] = 0.02,
    config: ConfigOpt = None,
) -> None:
    """Compare two runs; exit 1 if any pass rate dropped by more than --max-drop."""

    async def go() -> None:
        async with Container(load_config(config), no_judge=True) as container:
            (base_a, id_a), (base_b, id_b) = split_run_dir(run_a), split_run_dir(run_b)
            result = CompareRuns().execute(
                RunLocation(container.result_store(base_a), id_a),
                RunLocation(container.result_store(base_b), id_b),
                max_drop,
            )
        for flip in result.newly_failing[:20]:
            console.print(f"[red]▼[/] {flip.target}/{flip.case_id}: {flip.before} → {flip.after}")
        for missing in result.missing_targets:
            console.print(f"[yellow]![/] target {missing} missing from candidate run")
        console.print(
            f"{len(result.newly_failing)} newly failing, "
            f"{len(result.newly_passing)} newly passing cases"
        )
        if result.has_regression:
            console.print(comparison_table(result))
            raise typer.Exit(EXIT_FAILURE)
        console.print(f"[green]✓ No regression beyond {max_drop:.1%}[/]")

    run_async(go())


@app.command()
@handle_errors
def calibrate(
    run: Annotated[Path, typer.Option("--run", help="Run directory with judge verdicts.")],
    labels: Annotated[Path, typer.Option(help="CSV: case_id,target,[repeat],passed")],
    config: ConfigOpt = None,
) -> None:
    """Measure judge-vs-human agreement (percent agreement and Cohen's kappa)."""

    async def go() -> None:
        base_dir, run_id = split_run_dir(run)
        async with Container(load_config(config), no_judge=True) as container:
            stats = container.calibrate_judge(base_dir).execute(run_id, str(labels))
        console.print(agreement_table(stats))
        if stats.n == 0:
            err_console.print("[yellow]No labels matched a judge verdict in this run.[/]")

    run_async(go())


@app.command("import")
@handle_errors
def import_(
    dataset: Annotated[
        str, typer.Argument(help="xstest, ifeval, squad_v2, prompt_injections, bfcl or tau_bench")
    ],
    n: Annotated[int, typer.Option("--n", min=1, help="Cases to sample.")] = 25,
    out: Annotated[Path, typer.Option(help="Output directory.")] = Path("packs/imported"),
    seed: Annotated[int, typer.Option(help="Sampling seed (same seed = same cases).")] = 0,
    config: ConfigOpt = None,
) -> None:
    """Sample N cases from a public dataset into a pack (needs the [importers] extra)."""
    pack_name = f"{dataset}_{n}"
    out_ref = str(out / f"{pack_name}.jsonl")

    async def go() -> None:
        async with Container(load_config(config), no_judge=True) as container:
            outcome = container.import_dataset().execute(dataset, n, seed, out_ref, pack_name)
        console.print(f"[green]✓[/] wrote {outcome.cases} cases to {outcome.ref}")

    run_async(go())


if __name__ == "__main__":  # pragma: no cover
    app()
