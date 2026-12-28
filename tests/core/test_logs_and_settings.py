"""Logs never contain secrets; settings read locations from the environment."""

import json
import logging
from pathlib import Path

import pytest

from trellis_core.config.logs import RedactingFormatter, redact, secret_values
from trellis_core.config.runtime import RuntimeSettings

ENV = {"GROQ_API_KEY_2": "plainlooking-value", "HF_TOKEN": "short", "HOME": "/Users/someone"}


def test_only_secret_like_names_are_collected() -> None:
    assert secret_values(ENV) == ["plainlooking-value"]


@pytest.mark.parametrize(
    "secret",
    [
        "gsk_" + "a" * 24,
        "sk-or-v1-" + "b" * 24,
        "AIza" + "c" * 30,
        "hf_" + "d" * 24,
        "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----",
    ],
)
def test_key_shapes_are_redacted(secret: str) -> None:
    assert secret not in redact(f"failed with {secret} today")
    assert redact(f"failed with {secret} today").endswith("today")


@pytest.mark.parametrize("as_json", [False, True])
def test_messages_arguments_and_tracebacks_are_redacted(as_json: bool) -> None:
    formatter = RedactingFormatter(secret_values(ENV), as_json)
    try:
        raise ValueError("bad key plainlooking-value\n-----BEGIN PRIVATE KEY-----\nxyz")
    except ValueError as exc:
        info = (type(exc), exc, exc.__traceback__)
    record = logging.LogRecord("t", logging.ERROR, "", 0, "k=%s", ("plainlooking-value",), info)
    line = formatter.format(record)
    assert "plainlooking" not in line and "xyz" not in line
    if as_json:
        assert json.loads(line)["level"] == "ERROR" and "\n" not in line


def test_runtime_settings(tmp_path: Path) -> None:
    default = RuntimeSettings.from_env({})
    assert default.home == Path.home() / ".trellis" and default.firestore_credentials is None
    settings = RuntimeSettings.from_env(
        {"TRELLIS_HOME": str(tmp_path), "TRELLIS_FIRESTORE_CREDENTIALS": "~/k.json"}
    )
    assert settings.home == tmp_path and settings.firestore_credentials == Path.home() / "k.json"
