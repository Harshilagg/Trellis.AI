"""Structured logging that cannot print secrets."""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime

REDACTED = "[redacted]"
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)(_\d+)?$")
SECRET_SHAPES = re.compile(
    r"gsk_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{16,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)|"
    r"(?<=Bearer )[A-Za-z0-9._~+/=-]{8,}",
    re.DOTALL,
)
MIN_SECRET_CHARS = 8  # shorter values would redact ordinary words


def secret_values(env: Mapping[str, str]) -> list[str]:
    """Values of environment variables whose names look like secrets, longest first."""
    found = {v for k, v in env.items() if SECRET_NAME.search(k) and len(v) >= MIN_SECRET_CHARS}
    return sorted(found, key=len, reverse=True)


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Replace known secret values and anything shaped like a key."""
    for secret in secrets:
        text = text.replace(secret, REDACTED)
    return SECRET_SHAPES.sub(REDACTED, text)


class RedactingFormatter(logging.Formatter):
    """Formats a record (as text or one JSON object per line), then redacts the result."""

    def __init__(self, secrets: Iterable[str] = (), as_json: bool = False) -> None:
        super().__init__("%(levelname)s %(name)s: %(message)s")
        self._secrets = list(secrets)
        self._as_json = as_json

    def format(self, record: logging.LogRecord) -> str:
        """The finished, redacted line (tracebacks included)."""
        # Redact before JSON encoding too: escaping could otherwise hide a multi-line key.
        text = redact(super().format(record), self._secrets)
        if not self._as_json:
            return text
        when = datetime.fromtimestamp(record.created, UTC).isoformat()
        row = {"ts": when, "level": record.levelname, "logger": record.name, "message": text}
        return json.dumps(row, ensure_ascii=False)


def configure_logging(env: Mapping[str, str], verbose: bool = False, as_json: bool = False) -> None:
    """Send all logs to stderr through the redacting formatter."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(RedactingFormatter(secret_values(env), as_json))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO if verbose else logging.WARNING)
