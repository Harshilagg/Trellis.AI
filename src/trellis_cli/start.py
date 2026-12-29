"""Runs the API, the worker and the web interface as one: all start, and all stop together."""

from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path
from types import FrameType

from trellis_core.cli.common import console
from trellis_core.domain.errors import ConfigError

HOST = "127.0.0.1"
NODE = (20, 9)
BUILT_FROM = ("app", "components", "lib", "styles", "public", "proxy.ts", "instrumentation.ts",
              "next.config.ts", "package-lock.json")  # fmt: skip
STOP_WITHIN = 10.0
START_WITHIN = 60.0


def node_path() -> str:
    """Node.js, if it is new enough."""
    node = shutil.which("node")
    if node is None:
        raise ConfigError("the web interface needs Node.js 20.9 or newer: https://nodejs.org")
    said = subprocess.run([node, "--version"], capture_output=True, text=True, check=False).stdout
    found = re.match(r"v(\d+)\.(\d+)", said)
    if found is None or (int(found[1]), int(found[2])) < NODE:
        raise ConfigError(f"Node.js {said.strip() or '(unknown)'} is too old: 20.9 or newer needed")
    return node


def needs_build(frontend: Path) -> bool:
    """Whether the built interface is missing, or older than its source."""
    built = frontend / ".next" / "BUILD_ID"
    if not built.is_file():
        return True
    sources = [frontend / name for name in BUILT_FROM]
    docs = frontend.parent / "docs"
    return any(f.stat().st_mtime > built.stat().st_mtime for f in _files([*sources, docs]))


def _files(paths: Iterable[Path]) -> Iterable[Path]:
    for path in paths:
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from (p for p in path.rglob("*") if p.is_file())


def _reach(host: str) -> str:
    """Where this computer itself finds a program that listens there."""
    return HOST if host in ("0.0.0.0", "::", "localhost") else host.strip("[]")


def check_port(port: int, what: str, option: str) -> None:
    """Refuse a port that something else uses."""
    with socket.socket() as probe:
        if probe.connect_ex((HOST, port)) == 0:
            raise ConfigError(
                f"port {port} for the {what} is in use. Is Trellis already running? Stop it, or "
                f"choose another port with {option}"
            )


def start_all(
    frontend: Path, port: int, api_port: int, host: str = HOST, password: str | None = None
) -> None:
    """Start the three programs and wait. If one stops, all stop. Only the web listens on host."""
    if not (frontend / "package.json").is_file():
        raise ConfigError("no frontend folder here: start Trellis from its own folder")
    node = node_path()
    next_js = frontend / "node_modules" / "next" / "dist" / "bin" / "next"
    if not next_js.is_file():
        raise ConfigError("the web interface isn't installed: run  npm --prefix frontend ci")
    check_port(port, "web interface", "--port")
    check_port(api_port, "API", "--api-port")
    web_env = {
        # keys in the environment are none of the web interface's business
        **{k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ},
        "NODE_ENV": "production",
        "NEXT_TELEMETRY_DISABLED": "1",
        "TRELLIS_API_URL": f"http://{HOST}:{api_port}",
        **({"TRELLIS_ACCESS_PASSWORD": password} if password else {}),
    }
    if needs_build(frontend):
        console.print("Building the web interface. This takes a minute, and only after a change.")
        if subprocess.run([node, str(next_js), "build"], cwd=frontend, env=web_env).returncode:
            raise ConfigError("the web interface could not be built; the lines above say why")
    trellis = [sys.executable, "-c", "from trellis_cli.main import app; app()", "app"]
    run = {
        "API": ([*trellis, "serve", "--port", str(api_port)], Path.cwd(), None),
        "worker": ([*trellis, "worker"], Path.cwd(), None),
        "web interface": (
            [node, str(next_js), "start", "-H", host, "-p", str(port)], frontend, web_env,
        ),
    }  # fmt: skip
    running: dict[str, subprocess.Popen[bytes]] = {}
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        for name, (command, folder, env) in run.items():
            running[name] = subprocess.Popen(command, cwd=folder, env=env)
        _wait_for(_reach(host), port, running)
        console.print(f"\nTrellis is ready: http://{_reach(host)}:{port}   (Ctrl+C stops it)\n")
        if host not in (HOST, "localhost", "::1"):
            console.print(
                "Other computers can reach it with the access password. Without HTTPS in front of "
                "it, others on the network can read that password and your data.\n"
            )
        while (stopped := _stopped(running)) is None:
            time.sleep(0.5)
        raise ConfigError(f"the {stopped} stopped, so everything was stopped")
    except KeyboardInterrupt:
        console.print("Stopped.")
    finally:
        _stop(running.values())


def _interrupt(_signal: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def _stopped(running: dict[str, subprocess.Popen[bytes]]) -> str | None:
    return next((name for name, p in running.items() if p.poll() is not None), None)


def _wait_for(host: str, port: int, running: dict[str, subprocess.Popen[bytes]]) -> None:
    until = time.monotonic() + START_WITHIN
    while time.monotonic() < until:
        if stopped := _stopped(running):
            raise ConfigError(f"the {stopped} could not start; the lines above say why")
        with socket.socket() as probe:
            if probe.connect_ex((host, port)) == 0:
                return
        time.sleep(0.2)
    raise ConfigError("the web interface did not start in time")


def _stop(programs: Iterable[subprocess.Popen[bytes]]) -> None:
    programs = list(programs)
    for program in programs:
        if program.poll() is None:
            program.terminate()
    until = time.monotonic() + STOP_WITHIN
    for program in programs:
        try:
            program.wait(max(0.1, until - time.monotonic()))
        except subprocess.TimeoutExpired:
            program.kill()
