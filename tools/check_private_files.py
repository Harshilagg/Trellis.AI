"""Pre-commit and CI check: stop credentials and private case files from being committed.

Usage: python tools/check_private_files.py FILE...   (no files = every file git tracks)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# Case files that may be in the repo. Everything else that looks like one is refused.
PUBLIC_CASES = re.compile(
    r"^(packs/(general_v1|smoke_v1|bfsi_india_v0_public_sample)\.jsonl"
    r"|packs/imported/[a-z0-9_]+\.jsonl|tests/fixtures/.*)$"
)
PRIVATE_PATHS = re.compile(r"^(data/|runs/|\.env($|\.))|\.(jsonl|pdf|xlsx)$|(^|/)review\.csv$")
# The one settings file in the repo: names only, so nobody's key can be in it.
EXAMPLE = ".env.example"
FILLED_IN = re.compile(rb"^(?!\s*#)[^=\n]*=[ \t]*\S", re.MULTILINE)
SECRETS = re.compile(
    rb"-----BEGIN (RSA |EC )?PRIVATE KEY-----\\?n?[A-Za-z0-9+/]{20}|gsk_[A-Za-z0-9]{40,}"
    rb"|sk-or-v1-[a-f0-9]{40,}|AIza[A-Za-z0-9_-]{35}|hf_[A-Za-z0-9]{30,}"
)


def problem(path: str) -> str | None:
    """Why this file must not be committed, or None."""
    file = Path(path)
    if path == EXAMPLE:
        if file.is_file() and FILLED_IN.search(file.read_bytes()):
            return "has a value filled in; it may hold only empty names"
    elif PRIVATE_PATHS.search(path) and not PUBLIC_CASES.match(path):
        return "private data (cases, sources, reviews or runs stay out of the repo)"
    if file.is_file() and SECRETS.search(file.read_bytes()):
        return "contains something shaped like a private key or API key"
    return None


def main(paths: list[str]) -> int:
    """Print each problem; return 1 if there is any."""
    if not paths:
        listed = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True)
        paths = [p for p in listed.stdout.decode().split("\0") if p]
    found = [(p, why) for p in paths if (why := problem(p))]
    for path, why in found:
        print(f"{path}: {why}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
