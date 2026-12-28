"""GenerateReport use case: summarize a stored run and render it with every reporter."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from trellis_evals.domain.errors import PackValidationError
from trellis_evals.domain.ports import PackRepository, Reporter, ResultStore
from trellis_evals.domain.reports import RunReport
from trellis_evals.domain.scoring import latest_per_key, summarize_run

logger = logging.getLogger(__name__)


class GenerateReport:
    """Builds a RunReport from storage and writes one artifact per reporter."""

    def __init__(
        self, store: ResultStore, packs: PackRepository, reporters: Sequence[Reporter]
    ) -> None:
        self._store = store
        self._packs = packs
        self._reporters = reporters

    def build(self, run_id: str) -> RunReport:
        """Assemble the report data (inputs/contexts come from the pack if still present)."""
        manifest = self._store.load_manifest(run_id)
        results = latest_per_key(self._store.load_results(run_id))
        inputs: dict[str, str] = {}
        contexts: dict[str, list[str]] = {}
        metadata: dict[str, dict[str, Any]] = {}
        try:
            for case in self._packs.load(manifest.pack_ref).cases:
                inputs[case.id] = case.input_text()
                contexts[case.id] = case.context
                metadata[case.id] = dict(case.metadata)
        except PackValidationError:
            logger.warning("pack %s unavailable; report will omit inputs", manifest.pack_ref)
        return RunReport(
            manifest=manifest,
            summary=summarize_run(manifest, results, metadata),
            results=results,
            case_inputs=inputs,
            case_contexts=contexts,
            case_metadata=metadata,
        )

    def execute(self, run_id: str) -> list[str]:
        """Render and store every report; return the filenames written."""
        report = self.build(run_id)
        written: list[str] = []
        for reporter in self._reporters:
            rendered = reporter.render(report)
            self._store.write_artifact(run_id, rendered.filename, rendered.content)
            written.append(rendered.filename)
        return written
