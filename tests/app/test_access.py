"""What keeps others out without a sign-in: the address, its name, other websites, a password."""

import base64
import json
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.app.conftest import CASE, PREFIX, TARGET, Trellis
from trellis_api.app import create_app
from trellis_api.auth import check_address, is_this_computer
from trellis_app.storage.sqlite_store import BEFORE, OLD_TABLES, SqliteClientStore
from trellis_cli.main import app as cli
from trellis_core.domain.errors import ConfigError

ROOT = Path(__file__).parents[2]
PASSWORD = "open sesame 42"


def basic(password: str) -> dict[str, str]:
    return {"authorization": "Basic " + base64.b64encode(f"me:{password}".encode()).decode()}


@pytest.fixture
def locked(trellis: Trellis) -> TestClient:
    return TestClient(create_app(trellis.app, PASSWORD), base_url="http://office-mac:8600")


# ---------------------------------------------------------------- the default user
def test_the_first_start_creates_one_user_and_one_workspace(trellis: Trellis) -> None:
    t = trellis
    first = t.app.accounts.default()
    assert t.app.accounts.default() == first
    assert t.get("/me") == {
        "workspace": "My workspace", "name": "You", "products": {"evals": True, "security": False},
    }  # fmt: skip
    assert len(t.app.store.users()) == len(t.app.store.workspaces()) == 1


async def test_every_record_carries_both_ids(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": body["q"]}
    pack, target = t.add_pack(CASE), t.add_target()["id"]
    run = await t.finished(target_id=target, client_pack={"pack_id": pack})
    t.post(f"/runs/{run}/reports", {"format": "json"}, 201)
    t.post("/tokens", {"name": "ci"}, 201)
    me = t.app.accounts.default()
    with sqlite3.connect(t.home / "app" / "client.sqlite") as db:
        for table in OLD_TABLES:
            rows = db.execute(f"SELECT DISTINCT workspace_id, user_id FROM {table}").fetchall()
            assert rows == [(me.workspace_id, me.user_id)], table


# ---------------------------------------------------------------- names and other websites
def test_other_names_and_other_websites_are_refused(trellis: Trellis) -> None:
    http = trellis.http
    for path in (f"{PREFIX}/me", "/", "/openapi.json", "/docs"):
        for name in ("evil.example", "evil.example:8600", "127.0.0.1.evil.example"):
            assert http.get(path, headers={"host": name}).status_code == 400, (path, name)
    for name in ("127.0.0.1:8600", "localhost"):
        assert http.get(f"{PREFIX}/me", headers={"host": name}).status_code == 200
    body = {"name": "x"}
    for origin in ("https://evil.example", "http://localhost:9999", "null"):
        headers = {"origin": origin}
        assert http.post(f"{PREFIX}/packs", json=body, headers=headers).status_code == 401
    same = {"origin": "http://localhost"}
    assert http.post(f"{PREFIX}/packs", json=body, headers=same).status_code == 201


# ---------------------------------------------------------------- the access password
def test_with_a_password_nothing_is_answered_without_it(locked: TestClient) -> None:
    schema = locked.get("/openapi.json", headers=basic(PASSWORD)).json()
    calls = [(m, p) for p, methods in schema["paths"].items() for m in methods]
    assert len(calls) > 35
    calls += [("get", p) for p in ("/", "/docs", "/redoc", "/openapi.json", "/runs")]
    for method, path in calls:
        url = re.sub(r"[{}]", "", path)
        for headers in ({}, basic("wrong"), {"authorization": "Bearer trl_wrong"},
                        {"authorization": "Basic %%%"}):  # fmt: skip
            reply = locked.request(method, url, json={}, headers=headers)
            assert reply.status_code == 401, (method, path, headers)
            assert reply.headers["www-authenticate"].startswith("Basic")


def test_the_password_or_a_token_opens_it(locked: TestClient) -> None:
    me = f"{PREFIX}/me"
    assert locked.get(me, headers=basic(PASSWORD)).json()["name"] == "You"
    made = locked.post(f"{PREFIX}/tokens", json={"name": "ci"}, headers=basic(PASSWORD)).json()
    token = {"authorization": f"Bearer {made['secret']}"}
    assert locked.get(me, headers=token).json()["name"] == "API token ci"
    # the browser adds the password by itself, also when another website asks
    evil = {**basic(PASSWORD), "origin": "https://evil.example"}
    assert locked.post(f"{PREFIX}/packs", json={"name": "x"}, headers=evil).status_code == 401


# ---------------------------------------------------------------- the address
def test_which_addresses_only_this_computer_can_reach() -> None:
    for host in ("127.0.0.1", "127.0.0.5", "localhost", "::1", "[::1]"):
        assert is_this_computer(host), host
        check_address(host, None)
    for host in ("0.0.0.0", "::", "192.168.1.20", "office-mac", "", "127.0.0.1.evil.example"):
        assert not is_this_computer(host), host
        with pytest.raises(ConfigError, match="TRELLIS_ACCESS_PASSWORD"):
            check_address(host, None)
        check_address(host, PASSWORD)
        with pytest.raises(ConfigError, match="at least 12"):
            check_address(host, "short")


@pytest.mark.parametrize("command", ["start", "serve"])
@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20"])
def test_the_commands_refuse_to_start_there(
    command: str, host: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRELLIS_HOME", str(tmp_path))
    monkeypatch.setenv("TRELLIS_SECRET_KEY", "s" * 40)
    monkeypatch.delenv("TRELLIS_ACCESS_PASSWORD", raising=False)
    result = CliRunner().invoke(cli, ["app", command, "--host", host])
    assert result.exit_code != 0 and "TRELLIS_ACCESS_PASSWORD" in result.output


def test_the_log_of_a_real_server_holds_no_secret(tmp_path: Path) -> None:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    env = {
        "PATH": os.environ["PATH"], "TRELLIS_HOME": str(tmp_path), "TRELLIS_SECRET_KEY": "s" * 40,
        "TRELLIS_ACCESS_PASSWORD": PASSWORD, "GROQ_API_KEY": "gsk-known-key-1",
        "PYTHONPATH": str(ROOT / "src"),
    }  # fmt: skip
    command = [sys.executable, "-c", "from trellis_cli.main import app; app()", "app", "serve"]
    server = subprocess.Popen(
        [*command, "--host", "0.0.0.0", "--port", str(port)], cwd=ROOT, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )  # fmt: skip
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}{PREFIX}", timeout=10) as http:
            for _ in range(100):
                try:
                    assert http.get("/me").status_code == 401
                    break
                except httpx.TransportError:
                    time.sleep(0.2)
            http.headers.update(basic(PASSWORD))
            body = {"target": TARGET, "key": "system-known-key-2"}
            assert http.post("/targets", json=body).status_code == 201
            assert http.post("/targets", json={**body, "extra": 1, "target": 5}).status_code == 422
            models = http.get("/models")
            assert models.status_code == 200 and "API_KEY" not in models.text
            assert http.get("/me", headers=basic("wrong-known-3")).status_code == 401
    finally:
        server.send_signal(signal.SIGINT)
        said, _ = server.communicate(timeout=15)
    assert "http://0.0.0.0" in said
    encoded = basic(PASSWORD)["authorization"].removeprefix("Basic ")
    for secret in (PASSWORD, encoded, "gsk-known-key-1", "system-known-key-2", "wrong-known-3"):
        assert secret not in said


# ---------------------------------------------------------------- data from the version before
def make_old(file: Path) -> None:
    """Turn the tables back into those with organisations, a password and sessions."""
    with sqlite3.connect(file) as db:
        db.execute("ALTER TABLE workspaces RENAME TO orgs")
        db.execute("UPDATE orgs SET body = json_remove(body, '$.products')")
        db.execute("ALTER TABLE users RENAME COLUMN workspace_id TO org_id")
        db.execute(
            "UPDATE users SET body = json_set(json_remove(body, '$.workspace_id'), "
            "'$.org_id', org_id, '$.password_hash', 'salt$hash')"
        )
        for table, in_body in OLD_TABLES.items():
            db.execute(f"ALTER TABLE {table} RENAME COLUMN workspace_id TO org_id")
            db.execute(f"ALTER TABLE {table} DROP COLUMN user_id")
            if in_body:
                db.execute(
                    f"UPDATE {table} SET body = json_set(json_remove(body, '$.workspace_id', "
                    "'$.user_id'), '$.org_id', org_id)"
                )
        db.execute("INSERT INTO tokens SELECT 'h', 'ses_1', id, 'session', NULL, '{}' FROM orgs")
        db.execute("PRAGMA user_version = 0")


async def test_data_from_the_version_before_is_kept(trellis: Trellis) -> None:
    t = trellis
    t.network.answer = lambda body: {"reply": f"नमस्ते {body['q']}"}
    pack, target = t.add_pack(CASE), t.add_target(key="k-1")["id"]
    run = await t.finished(target_id=target, client_pack={"pack_id": pack})
    t.post(f"/runs/{run}/reports", {"format": "html"}, 201)
    t.post("/tokens", {"name": "ci"}, 201)
    paths = ("/me", "/targets", "/packs", f"/packs/{pack}/cases", f"/packs/{pack}/versions",
             "/runs", f"/runs/{run}/results", f"/runs/{run}/cases", "/reports", "/tokens",
             "/audit", "/settings")  # fmt: skip
    before = {path: t.get(path) for path in paths}
    folder = t.home / "app"
    make_old(folder / "client.sqlite")

    SqliteClientStore(folder)
    assert {path: t.get(path) for path in paths} == before
    assert (folder / BEFORE).stat().st_mode & 0o777 == 0o600
    with sqlite3.connect(folder / "client.sqlite") as db:
        assert "password_hash" not in json.dumps(db.execute("SELECT body FROM users").fetchall())
        assert db.execute("SELECT COUNT(*) FROM tokens WHERE kind = 'session'").fetchone() == (0,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    SqliteClientStore(folder)  # the second start changes nothing
    assert {path: t.get(path) for path in paths} == before
    # the copy must not outlive what the user deletes
    t.post("/delete-all-data", {"confirm": "delete all data"})
    assert not (folder / BEFORE).exists()


def test_data_from_a_newer_version_is_left_alone(tmp_path: Path) -> None:
    SqliteClientStore(tmp_path)
    with sqlite3.connect(tmp_path / "client.sqlite") as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(ConfigError, match="newer version"):
        SqliteClientStore(tmp_path)
