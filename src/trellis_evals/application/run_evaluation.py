"""RunEvaluation use case: run a pack against targets with concurrency, repeats and resume."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from trellis_evals.application.case_executor import CaseExecutor, PreparedCase
from trellis_evals.application.validate_pack import ValidatePack
from trellis_evals.domain.errors import ConfigError
from trellis_evals.domain.models import CaseKey, CaseResult, JudgeIdentity
from trellis_evals.domain.ports import Clock, ProgressListener, ResultStore, Target, TargetResolver
from trellis_evals.domain.reports import RunManifest, RunSummary
from trellis_evals.domain.scoring import latest_per_key, summarize_run


@dataclass(frozen=True)
class RunRequest:
    """What the caller wants to run. For resume, only run_id is needed."""

    pack_ref: str = ""
    target_names: tuple[str, ...] = ()
    repeats: int = 1
    run_id: str | None = None
    resume: bool = False


@dataclass(frozen=True)
class RunOutcome:
    """The finished run: its manifest, summary and every (deduplicated) result."""

    manifest: RunManifest
    summary: RunSummary
    results: list[CaseResult]


@dataclass(frozen=True)
class _Job:
    prepared: PreparedCase
    target: Target
    repeat: int


def plan_jobs(
    prepared: list[PreparedCase], targets: list[Target], repeats: int, done: set[CaseKey]
) -> list[_Job]:
    """Every (target, case, repeat) not already completed successfully."""
    jobs: list[_Job] = []
    for target in targets:
        for item in prepared:
            for repeat in range(repeats):
                key = CaseKey(case_id=item.case.id, target=target.name, repeat=repeat)
                if key not in done:
                    jobs.append(_Job(item, target, repeat))
    return jobs


class RunEvaluation:
    """Orchestrates a run. Knows nothing about HTTP, files or terminals: only ports."""

    def __init__(
        self,
        validator: ValidatePack,
        store: ResultStore,
        resolve_target: TargetResolver,
        executor: CaseExecutor,
        clock: Clock,
        concurrency: int = 8,
        judge_identity: JudgeIdentity | None = None,
    ) -> None:
        self._validator = validator
        self._store = store
        self._resolve_target = resolve_target
        self._executor = executor
        self._clock = clock
        self._concurrency = max(1, concurrency)
        self._judge_identity = judge_identity

    async def execute(
        self, request: RunRequest, progress: ProgressListener | None = None
    ) -> RunOutcome:
        """Run (or resume) and return the outcome; results are stored as they complete."""
        manifest = self._resume_manifest(request) if request.resume else self._new_manifest(request)
        _, prepared = self._validator.prepare(manifest.pack_ref)
        targets = [self._resolve_target(name) for name in manifest.targets]
        done = {r.key for r in self._store.load_results(manifest.run_id) if r.error is None}
        jobs = plan_jobs(prepared, targets, manifest.repeats, done)
        if progress:
            progress.on_start(total=len(jobs) + len(done), already_done=len(done))
        await self._run_jobs(manifest.run_id, jobs, progress)
        results = latest_per_key(self._store.load_results(manifest.run_id))
        return RunOutcome(manifest, summarize_run(manifest, results), results)

    def _new_manifest(self, request: RunRequest) -> RunManifest:
        if not request.target_names:
            raise ConfigError("at least one target is required")
        pack, _ = self._validator.prepare(request.pack_ref)
        now = self._clock.now()
        manifest = RunManifest(
            run_id=request.run_id or f"{now:%Y%m%d-%H%M%S}-{pack.name}",
            pack_name=pack.name,
            pack_ref=request.pack_ref,
            targets=list(request.target_names),
            repeats=request.repeats,
            created_at=now,
            judge=self._judge_identity,
        )
        self._store.create_run(manifest)
        return manifest

    def _resume_manifest(self, request: RunRequest) -> RunManifest:
        if not request.run_id:
            raise ConfigError("--resume needs the run id / run directory to continue")
        return self._store.load_manifest(request.run_id)

    async def _run_jobs(
        self, run_id: str, jobs: list[_Job], progress: ProgressListener | None
    ) -> None:
        semaphore = asyncio.Semaphore(self._concurrency)

        async def run_one(job: _Job) -> None:
            async with semaphore:
                result = await self._executor.execute(job.prepared, job.target, job.repeat)
            self._store.append(run_id, result)
            if progress:
                progress.on_result(result)

        await asyncio.gather(*(run_one(job) for job in jobs))
