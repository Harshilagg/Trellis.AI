"""File-based ResultStore: runs/<run_id>/{manifest.json, results.jsonl, reports...}."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from pydantic import ValidationError

from trellis_evals.domain.errors import RunNotFoundError
from trellis_evals.domain.models import CaseResult
from trellis_evals.domain.reports import RunManifest

logger = logging.getLogger(__name__)

MANIFEST_FILE = "manifest.json"
RESULTS_FILE = "results.jsonl"


class JsonlResultStore:
    """Appends each result as one JSON line and fsyncs, so a crash loses at most one line."""

    def __init__(self, base_dir: Path) -> None:
        self._base = base_dir

    def run_dir(self, run_id: str) -> Path:
        """Directory holding a run's files."""
        return self._base / run_id

    def create_run(self, manifest: RunManifest) -> None:
        """Create the run directory and write manifest.json."""
        directory = self.run_dir(manifest.run_id)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=2), "utf-8")

    def load_manifest(self, run_id: str) -> RunManifest:
        """Read manifest.json or raise RunNotFoundError."""
        path = self.run_dir(run_id) / MANIFEST_FILE
        if not path.is_file():
            raise RunNotFoundError(f"no run at {self.run_dir(run_id)}")
        return RunManifest.model_validate_json(path.read_text("utf-8"))

    def append(self, run_id: str, result: CaseResult) -> None:
        """Append one result line and flush it to disk immediately."""
        path = self.run_dir(run_id) / RESULTS_FILE
        with path.open("a", encoding="utf-8") as handle:
            handle.write(result.model_dump_json() + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def load_results(self, run_id: str) -> list[CaseResult]:
        """Read all results; a truncated last line (from a crash) is skipped with a warning."""
        path = self.run_dir(run_id) / RESULTS_FILE
        if not path.is_file():
            return []
        results: list[CaseResult] = []
        for line_no, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                results.append(CaseResult.model_validate_json(line))
            except ValidationError:
                logger.warning("skipping unreadable result line %d in %s", line_no, path)
        return results

    def write_artifact(self, run_id: str, filename: str, content: str) -> None:
        """Write a report file next to the results."""
        (self.run_dir(run_id) / filename).write_text(content, encoding="utf-8")
