"""`trellis app`: the client product on this computer (API, worker, web interface)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from trellis_core.cli.common import ENV_FILE, console, handle_errors
from trellis_core.config.runtime import RuntimeSettings
from trellis_core.domain.errors import ConfigError
from trellis_core.guard.llm_guard import check_env_file

if TYPE_CHECKING:
    from trellis_app.container import AppContainer
    from trellis_app.ports import SecretStore

SECRET_KEY = "TRELLIS_SECRET_KEY"

app = typer.Typer(help="Trellis for clients, on this computer.", no_args_is_help=True)


def _container() -> AppContainer:
    try:
        import fastapi  # noqa: F401
        import keyring  # noqa: F401
        import uvicorn  # noqa: F401
    except ModuleNotFoundError as exc:
        raise ConfigError("the app needs an extra install: uv sync --extra app") from exc
    from trellis_api.library import SampleLibrary
    from trellis_app.container import AppContainer

    check_env_file(ENV_FILE)
    root = Path.cwd()
    library = SampleLibrary(root / "packs")
    return AppContainer(
        root, RuntimeSettings.from_env(os.environ).home, lambda: library, _secrets(os.environ)
    )


def _secrets(env: Mapping[str, str]) -> SecretStore | None:
    """An encrypted file where there is no keychain (Docker). None = the system's keychain."""
    key = env.get(SECRET_KEY, "").strip()
    if not key:
        return None
    from trellis_app.adapters.secrets import EncryptedFileSecrets

    return EncryptedFileSecrets(RuntimeSettings.from_env(env).home / "app" / "keys.json", key)


Host = Annotated[
    str, typer.Option(help="Where to listen. Other computers can only come in with a password.")
]


def _password(host: str) -> str | None:
    """The access password, or a refusal if this address needs one."""
    from trellis_api.auth import PASSWORD, check_address

    password = os.environ.get(PASSWORD) or None
    check_address(host, password)
    return password


@app.command()
@handle_errors
def start(
    port: Annotated[int, typer.Option(min=1024, max=65535, help="The web interface.")] = 3000,
    api_port: Annotated[int, typer.Option(min=1024, max=65535, help="The API.")] = 8600,
    host: Host = "127.0.0.1",
) -> None:
    """Start everything: the API, the worker and the web interface. Ctrl+C stops all three."""
    _container()  # says what is missing before anything starts
    from trellis_cli.start import start_all

    start_all(Path.cwd() / "frontend", port, api_port, host, _password(host))


@app.command()
@handle_errors
def serve(
    port: Annotated[int, typer.Option(min=1024, max=65535)] = 8600, host: Host = "127.0.0.1"
) -> None:
    """Serve only the API at http://127.0.0.1:PORT."""
    container = _container()
    password = _password(host)
    container.accounts.default()  # the first start creates the user and the workspace
    import uvicorn

    from trellis_api.app import create_app

    console.print(f"API: http://{host}:{port}/docs (Ctrl+C stops). Runs need: trellis app worker")
    uvicorn.run(create_app(container, password), host=host, port=port, log_level="warning")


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
