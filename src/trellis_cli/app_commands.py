"""`trellis app`: the client product on this computer (API, worker, password reset)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from trellis_core.cli.common import ENV_FILE, console, handle_errors
from trellis_core.config.runtime import RuntimeSettings
from trellis_core.domain.errors import ConfigError
from trellis_core.guard.llm_guard import check_env_file
from trellis_data.container import DataContainer, DataPaths

if TYPE_CHECKING:
    from trellis_app.container import AppContainer

app = typer.Typer(help="Trellis for clients, on this computer.", no_args_is_help=True)


def _container() -> AppContainer:
    try:
        import fastapi  # noqa: F401
        import keyring  # noqa: F401
        import uvicorn  # noqa: F401
    except ModuleNotFoundError as exc:
        raise ConfigError("the app needs an extra install: uv sync --extra app") from exc
    from trellis_api.library import TrellisLibrary
    from trellis_app.container import AppContainer

    check_env_file(ENV_FILE)
    root = Path.cwd()
    data = DataContainer(DataPaths(root))
    library = TrellisLibrary(lambda: data.taxonomy, lambda: data.shared_store().query())
    return AppContainer(root, RuntimeSettings.from_env(os.environ).home, lambda: library)


@app.command()
@handle_errors
def serve(port: Annotated[int, typer.Option(min=1024, max=65535)] = 8600) -> None:
    """Serve the API at http://127.0.0.1:PORT, for this computer only."""
    container = _container()
    import uvicorn

    from trellis_api.app import HOST, create_app

    console.print(f"API: http://{HOST}:{port}/docs (Ctrl+C stops). Also start: trellis app worker")
    uvicorn.run(create_app(container), host=HOST, port=port, log_level="warning")


@app.command()
@handle_errors
def worker(
    once: Annotated[bool, typer.Option("--once", help="Stop when nothing is left to do.")] = False,
) -> None:
    """Run queued jobs. Keep it on while runs are waiting."""
    container = _container()
    from trellis_worker.main import run

    console.print("Worker running (Ctrl+C stops; a run in progress goes on next time).")
    try:
        run(container, once)
    except KeyboardInterrupt:
        console.print("Stopped.")


@app.command("reset-password")
@handle_errors
def reset_password() -> None:
    """Set a new password for the owner account, and sign everyone out."""
    accounts = _container().accounts
    password = typer.prompt("New password", hide_input=True, confirmation_prompt=True)
    console.print(f"Password changed for {accounts.reset_password(password)}.")
