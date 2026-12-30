"""The engine's view of one run in the client store."""

from __future__ import annotations

from trellis_app.domain.redaction import redact_result
from trellis_app.ports import WorkerStore
from trellis_core.domain.cases import TestPack
from trellis_core.domain.errors import RunNotFoundError
from trellis_core.domain.reports import RunManifest
from trellis_core.domain.results import CaseResult, ClaimResult


class RunStore:
    """ResultStore and PackRepository for one workspace."""

    def __init__(
        self, store: WorkerStore, workspace_id: str, keep_traces: bool, secrets: list[str]
    ) -> None:
        """secrets: values that must never be stored, such as the target's key."""
        self._store = store
        self._workspace = workspace_id
        self._keep_traces = keep_traces
        self._secrets = secrets

    def load(self, ref: str) -> TestPack:
        """The frozen cases of the run."""
        return self._store.run_cases(self._workspace, ref)

    def save(self, pack: TestPack, ref: str) -> None:
        """Not used: a run's cases never change."""
        raise NotImplementedError

    def create_run(self, manifest: RunManifest) -> None:
        """Remember the manifest."""
        self._store.save_manifest(self._workspace, manifest)

    def load_manifest(self, run_id: str) -> RunManifest:
        """The manifest."""
        manifest = self._store.manifest(self._workspace, run_id)
        if manifest is None:
            raise RunNotFoundError("the run has not started")
        return manifest

    def append(self, run_id: str, result: CaseResult) -> None:
        """Save an answer, after grading, without secrets and without an unwanted trace."""
        if not self._keep_traces:
            result = _without_trace(result)
        self._store.save_result(self._workspace, run_id, redact_result(result, self._secrets))

    def load_results(self, run_id: str) -> list[CaseResult]:
        """Every answer so far."""
        return self._store.results(self._workspace, run_id)

    def write_artifact(self, run_id: str, filename: str, content: str) -> None:
        """Not used: reports are made on request."""
        raise NotImplementedError


def _without_trace(result: CaseResult) -> CaseResult:
    """Also without what an AI grader quoted from the trace."""

    def drop(claim: ClaimResult) -> ClaimResult:
        if not claim.source.startswith(("Passage ", "Step ")):
            return claim
        return claim.model_copy(update={"evidence": "", "note": "the quote was not stored"})

    grades = [
        g.model_copy(
            update={"result": g.result.model_copy(update={"claims": [*map(drop, g.result.claims)]})}
        )
        if g.result.claims
        else g
        for g in result.grades
    ]
    return result.model_copy(update={"trace": None, "grades": grades})
