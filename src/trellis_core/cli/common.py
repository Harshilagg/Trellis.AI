"""What every `trellis <product>` command group shares."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar

import typer
from rich.console import Console
from rich.table import Table

from trellis_core.domain.errors import TrellisError
from trellis_core.guard.llm_guard import Budget

console = Console()
err_console = Console(stderr=True)

EXIT_FAILURE = 1  # regression found / pack invalid / security gate failed
EXIT_ERROR = 2  # bad config, missing files, a cap or a safety stop

ENV_FILE = Path(".env")
T = TypeVar("T")


def handle_errors(func: Callable[..., T]) -> Callable[..., T]:
    """Turn TrellisErrors into a red message and exit code 2 instead of a traceback."""

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> T:
        try:
            return func(*args, **kwargs)
        except TrellisError as exc:
            err_console.print("[bold red]Error:[/]", end=" ")
            err_console.print(str(exc), markup=False)
            raise typer.Exit(EXIT_ERROR) from exc

    return wrapper


def print_free_evidence(verified: Mapping[tuple[str, str], str]) -> None:
    """One line per model: why it is considered free."""
    for (provider, model), evidence in verified.items():
        console.print(f"free: {provider}/{model}: {evidence}", markup=False, emoji=False)


def print_skipped(budget: Budget) -> None:
    """Report every model the breaker is skipping today."""
    for name, why in budget.skipped_today().items():
        err_console.print(f"[bold yellow]Skipped for the rest of today:[/] {name} ({why})")


def usage_table(budget: Budget, planned: Mapping[str, int] | None, title: str) -> Table:
    """Requests per model and key. Pass `planned` ({model name: requests}) for a dry run."""
    count_column = "requests" if planned is None else "planned"
    table = Table("provider", "key", "model", count_column, "used 24h", "left", title=title)
    for llm in budget.models.models:
        if planned is None:
            count = budget.this_run[(llm.provider, llm.model)]
            if not count:
                continue
        elif llm.name not in planned:
            continue
        else:
            count = planned[llm.name]
        left = budget.remaining(llm)
        key_name = budget.models.providers[llm.provider].api_key_env
        row = (llm.provider, key_name, llm.model, count, left.used_24h, left.left)
        table.add_row(*(str(value) for value in row))
    return table
