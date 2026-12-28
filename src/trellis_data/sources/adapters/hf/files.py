"""Download dataset files at a pinned revision into the local cache and read them as rows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from trellis_core.domain.errors import DatasetImportError
from trellis_core.importing import INSTALL_HINT, Row
from trellis_data.sources.public import PublicDatasetSpec

FILE_KEY = "_file"  # each row records which file it came from (e.g. English/ or Hindi/)


def _download(spec: PublicDatasetSpec, filename: str, cache_dir: Path) -> Path:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise DatasetImportError(INSTALL_HINT) from exc
    try:
        return Path(
            hf_hub_download(
                repo_id=spec.repo,
                filename=filename,
                repo_type="dataset",
                revision=spec.revision,
                cache_dir=str(cache_dir),
            )
        )
    except Exception as exc:  # gated, missing, network: all reported the same way
        raise DatasetImportError(
            f"{spec.repo}@{spec.revision[:7]}/{filename}: {type(exc).__name__}"
        ) from exc


def _squad_rows(data: dict[str, Any]) -> list[Row]:
    """Flatten SQuAD-style JSON ({data: [{paragraphs: [{context, qas}]}]}) into rows."""
    rows: list[Row] = []
    for article in data.get("data", []):
        for paragraph in article.get("paragraphs", []):
            for qa in paragraph.get("qas", []):
                rows.append({**qa, "context": paragraph.get("context", "")})
    return rows


def _read(path: Path) -> list[Row]:
    if path.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError as exc:
            raise DatasetImportError(INSTALL_HINT) from exc
        rows: list[Row] = pq.read_table(path).to_pylist()
        return rows
    text = path.read_text("utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, dict) and "data" in data:
        return _squad_rows(data)
    if isinstance(data, list):
        return data
    raise DatasetImportError(f"{path.name}: unrecognised JSON layout")


def pinned_rows(spec: PublicDatasetSpec, cache_dir: Path) -> list[Row]:
    """All rows of all the spec's files, each tagged with its file name."""
    rows: list[Row] = []
    for filename in spec.files:
        for row in _read(_download(spec, filename, cache_dir)):
            rows.append({**row, FILE_KEY: filename})
    return rows
