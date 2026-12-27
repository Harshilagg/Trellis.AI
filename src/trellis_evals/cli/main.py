"""Trellis CLI. Thin by design: parse arguments -> call a use case -> print the result."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable, Coroutine
from dataclasses import replace
from functools import wraps
from pathlib import Path
from typing import Annotated, Any, TypeVar

import typer
from rich.table import Table

from trellis_core.errors import RunAbort
from trellis_core.llm_guard import (
    Budget,
    GuardedTransport,
    UsageLedger,
    append_run_log,
    load_models_file,
    verify_free,
)
from trellis_core.llm_models import LLMRole, ModelsFile
from trellis_evals.adapters.storage.jsonl_result_store import JsonlResultStore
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
from trellis_evals.config import AppConfig, apply_models_file, load_config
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


USAGE_DIR = Path("data/cache/usage")


def _guard(
    config: AppConfig, models: ModelsFile, targets: list[str], run_label: str
) -> tuple[Budget, dict[tuple[str, str], str]]:
    """Check targets are ranked models, verify every chosen model is free, build the budget."""
    ranked = {m.name for m in models.by_role(LLMRole.RANKED)}
    unknown = [t for t in targets if t not in ranked]
    if unknown:
        raise typer.BadParameter(
            f"not ranked models in --models: {unknown}; ranked: {sorted(ranked)}"
        )
    chosen = [models.get(t) for t in targets] + models.by_role(LLMRole.JUDGE)
    verified = run_async(verify_free(models, chosen, os.environ))
    for (provider, model), evidence in verified.items():
        console.print(f"free: {provider}/{model}: {evidence}", markup=False, emoji=False)
    budget = Budget(models, UsageLedger(USAGE_DIR / "requests.jsonl"), run_label)
    return budget, verified


def _usage_rows(budget: Budget, planned: dict[str, int] | None, title: str) -> Table:
    table = Table(title=title)
    for column in (
        "provider",
        "model",
        "planned" if planned is not None else "requests",
        "used 24h",
        "left",
    ):
        table.add_column(column)
    for llm in budget.models.models:
        count = (
            (planned or {}).get(llm.name)
            if planned is not None
            else budget.this_run[(llm.provider, llm.model)]
        )
        if not count:
            continue
        left = budget.remaining(llm)
        table.add_row(llm.provider, llm.model, str(count), str(left.used_24h), str(left.left))
    return table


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
    models: Annotated[
        Path | None,
        typer.Option(
            help="config/models.yaml: ranked models as targets, its judge, free-tier guard."
        ),
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print planned requests per model; call nothing.")
    ] = False,
    label: Annotated[
        str | None, typer.Option(help="Banner shown on every report, e.g. 'Preview: ...'.")
    ] = None,
    config: ConfigOpt = None,
) -> None:
    """Run a pack against one or more targets, then write all reports."""
    base_dir, request = build_run_request(pack, target or [], repeats, resume, run_dir)
    if label:
        request = replace(request, label=label)
    app_config = load_config(config)
    budget: Budget | None = None
    transport = None
    if models is not None:
        models_file = load_models_file(models)
        app_config = apply_models_file(app_config, models_file)
        names = list(request.target_names)
        if resume:
            store = JsonlResultStore(base_dir or app_config.run.output_dir)
            names = store.load_manifest(request.run_id or "").targets
        label = f"run-{request.run_id or 'new'}"
        budget, verified = _guard(app_config, models_file, names, label)
        transport = GuardedTransport(budget, verified)
    elif dry_run:
        raise typer.BadParameter("--dry-run needs --models (the free-tier caps live there)")

    async def go() -> None:
        async with Container(app_config, no_judge=no_judge, transport=transport) as container:
            if dry_run:
                plan = container.run_evaluation(base_dir, concurrency).plan(request)
                judge = app_config.judge
                planned = {name: calls for name, (calls, _) in plan.items()}
                if judge is not None and not no_judge and budget is not None:
                    judge_name = budget.models.by_role(LLMRole.JUDGE)[0].name
                    planned[judge_name] = sum(j for _, j in plan.values())
                assert budget is not None
                console.print(_usage_rows(budget, planned, "Dry run: requests this run would make"))
                console.print(
                    "Planned = first attempts (each retry counts against the cap too; judge "
                    "cache hits reduce it). The run stops cleanly at 'left' and resumes."
                )
                return
            try:
                with RichProgress() as progress:
                    outcome = await container.run_evaluation(base_dir, concurrency).execute(
                        request, progress
                    )
            except RunAbort as exc:
                where = Path(base_dir or app_config.run.output_dir) / (exc.run_id or "?")
                err_console.print(f"[bold yellow]Stopped:[/] {exc}")
                err_console.print(
                    f"Resume later with: trellis run --resume --run-dir {where} "
                    + (f"--models {models}" if models else "")
                )
                raise typer.Exit(EXIT_ERROR) from exc
            finally:
                if budget is not None:
                    append_run_log(USAGE_DIR / "runs.jsonl", budget)
                    console.print(_usage_rows(budget, None, "Usage this run"))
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
