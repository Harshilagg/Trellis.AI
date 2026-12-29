"""`trellis app start`, and the API schema the web interface is typed from."""

import os
import runpy
import socket
import stat
from pathlib import Path

import pytest

from trellis_cli import start
from trellis_core.domain.errors import ConfigError

ROOT = Path(__file__).parents[2]


def fake_node(folder: Path, version: str) -> None:
    node = folder / "node"
    node.write_text(f"#!/bin/sh\necho {version}\n")
    node.chmod(node.stat().st_mode | stat.S_IXUSR)


@pytest.mark.parametrize(("version", "fine"), [("v20.9.0", True), ("v18.20.1", False), ("", False)])
def test_node_must_be_new_enough(
    version: str, fine: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_node(tmp_path, version)
    monkeypatch.setenv("PATH", f"{tmp_path}:/bin")
    if fine:
        assert start.node_path() == str(tmp_path / "node")
        return
    with pytest.raises(ConfigError, match=r"20\.9 or newer"):
        start.node_path()


def test_no_node_at_all(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ConfigError, match=r"nodejs\.org"):
        start.node_path()


def test_it_builds_only_after_a_change(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    frontend = tmp_path / "frontend"
    (frontend / "app").mkdir(parents=True)
    (frontend / ".next").mkdir()
    page = frontend / "app" / "page.tsx"
    page.write_text("x")
    assert start.needs_build(frontend)
    built = frontend / ".next" / "BUILD_ID"
    built.write_text("1")
    os.utime(page, (1, 1))
    assert not start.needs_build(frontend)
    (tmp_path / "docs" / "guide.md").write_text("changed")
    os.utime(built, (2, 2))
    assert start.needs_build(frontend)


def test_a_port_in_use_is_refused() -> None:
    with socket.socket() as other:
        other.bind((start.HOST, 0))
        other.listen()
        with pytest.raises(ConfigError, match="already running"):
            start.check_port(other.getsockname()[1], "API", "--api-port")


def test_the_web_interface_has_the_current_schema() -> None:
    tool = runpy.run_path(str(ROOT / "tools" / "openapi.py"))
    assert tool["FILE"].read_text("utf-8") == tool["schema"](), (
        "run: uv run python tools/openapi.py && npm --prefix frontend run api"
    )
