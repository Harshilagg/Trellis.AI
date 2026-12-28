"""Backups: every case, old version, source and pack in one gzipped JSONL file."""

from __future__ import annotations

import gzip
import json
import os
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from trellis_data.domain.errors import StorageError
from trellis_data.domain.tags import StoredCase
from trellis_data.storage.local_store import LocalJsonStore

EVERY = timedelta(days=7)
PREFIX = "cases-"
STAMP = "%Y%m%d-%H%M%S"
Documents = dict[str, dict[str, Any]]


def is_due(folder: Path, now: datetime) -> bool:
    """True if the newest backup is a week old, or there is none."""
    names = [p.name.removeprefix(PREFIX).split(".")[0] for p in folder.glob(f"{PREFIX}*.jsonl.gz")]
    times = [datetime.strptime(n, STAMP).replace(tzinfo=now.tzinfo) for n in names]
    return not times or now - max(times) >= EVERY


def write_backup(
    folder: Path,
    cases: Sequence[StoredCase],
    documents: Mapping[str, Mapping[str, Any]],
    now: datetime,
) -> Path:
    """Write the file, read it back, and only then give it its final name."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{PREFIX}{now:{STAMP}}.jsonl.gz"
    partial = path.with_suffix(".partial")
    header = {"format": 1, "cases": len(cases), "documents": len(documents)}
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as raw, gzip.open(raw, "wt", encoding="utf-8") as out:
        out.write(json.dumps(header) + "\n")
        for case in cases:
            row = {"hash": case.record_hash, "case": case.model_dump(mode="json")}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
        for name, data in documents.items():
            out.write(json.dumps({"path": name, "data": data}, ensure_ascii=False) + "\n")
    if read_backup(partial) != (list(cases), {k: dict(v) for k, v in documents.items()}):
        raise StorageError("the backup doesn't read back the same; it was not kept")
    partial.replace(path)
    return path


def read_backup(path: Path) -> tuple[list[StoredCase], Documents]:
    """Every case and document in a backup, checked against its counts and hashes."""
    cases: list[StoredCase] = []
    documents: Documents = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as lines:
            header = json.loads(next(lines))
            for line in lines:
                row = json.loads(line)
                if "path" in row:
                    documents[row["path"]] = row["data"]
                    continue
                case = StoredCase.model_validate(row["case"])
                if case.record_hash != row["hash"]:
                    raise StorageError(f"{path.name}: {case.id} doesn't match its hash")
                cases.append(case)
    except (OSError, EOFError, StopIteration, KeyError, ValueError, ValidationError) as exc:
        raise StorageError(f"{path.name} is not a readable backup") from exc
    if (len(cases), len(documents)) != (header.get("cases"), header.get("documents")):
        raise StorageError(f"{path.name} is incomplete")
    return cases, documents


def restore_to_folder(path: Path, folder: Path) -> tuple[int, int]:
    """Unpack a backup into an empty folder; returns (cases, other documents)."""
    if folder.exists() and any(folder.iterdir()):
        raise StorageError(f"{folder} is not empty")
    cases, documents = read_backup(path)
    store = LocalJsonStore(folder)
    store.upsert_many(cases, {})
    if store.query() != sorted(cases, key=lambda c: c.id):
        raise StorageError("the restored cases don't match the backup")
    out = folder / "documents.json"
    out.write_text(json.dumps(documents, ensure_ascii=False, indent=1), "utf-8")
    out.chmod(0o600)
    return len(cases), len(documents)
