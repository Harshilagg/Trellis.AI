"""RunEvaluation use case: run a pack against targets with concurrency, repeats and resume."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from trellis_core.domain.enums import Verdict
from trellis_core.domain.errors import ConfigError, ModelSkipped, RunAbort
from trellis_core.domain.reports import RunManifest, RunSummary
from trellis_core.domain.results import CaseKey, CaseResult, JudgeIdentity
from trellis_core.engine.case_executor import CaseExecutor, PreparedCase, finish_grades
from trellis_core.engine.validate_pack import ValidatePack
from trellis_core.ports.evaluation import (
    Clock,
    ProgressListener,
    ResultStore,
    Target,
    TargetResolver,
)
from trellis_core.stats.scoring import latest_per_key, summarize_run

JUDGE_GRADER = "llm_judge"


@dataclass(frozen=True)
class RunRequest:
    """What the caller wants to run.

    For resume, only run_id is needed; target_names then limits it to some of the run's targets.
    """

    pack_ref: str = ""
    target_names: tuple[str, ...] = ()
    repeats: int = 1
    run_id: str | None = None
    resume: bool = False
    label: str | None = None
    system_prompt: str | None = None  # new runs only; a resumed run keeps its own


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
    saved: CaseResult | None = None  # already answered: only its judge verdict is missing


def awaits_verdict(result: CaseResult) -> bool:
    """Answered, but a verdict or a ready-made check still needs a judge call that failed."""
    if result.awaiting_check and result.error is None:
        return True
    return result.awaiting_judge and result.verdict is Verdict.SKIPPED


def is_done(result: CaseResult) -> bool:
    """Finished for resume: answered, and no judge call is missing that would change anything."""
    return result.error is None and not awaits_verdict(result)


def plan_jobs(
    prepared: list[PreparedCase],
    targets: list[Target],
    repeats: int,
    earlier: dict[CaseKey, CaseResult],
) -> list[_Job]:
    """Every (target, case, repeat) not already completed successfully.

    A saved answer that only lacks its judge verdict is judged again, never asked for again.
    """
    jobs: list[_Job] = []
    for target in targets:
        for item in prepared:
            for repeat in range(repeats):
                key = CaseKey(case_id=item.case.id, target=target.name, repeat=repeat)
                before = earlier.get(key)
                if before is None or before.error is not None:
                    jobs.append(_Job(item, target, repeat))
                elif not is_done(before):
                    jobs.append(_Job(item, target, repeat, saved=before))
    return jobs


def _chosen(request: RunRequest, manifest: RunManifest) -> list[str]:
    """The run's targets, or only the requested ones when resuming."""
    unknown = sorted(set(request.target_names) - set(manifest.targets))
    if unknown:
        raise ConfigError(f"not targets of this run: {', '.join(unknown)}")
    return [t for t in manifest.targets if not request.target_names or t in request.target_names]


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
        targets = [self._resolve_target(name) for name in _chosen(request, manifest)]
        earlier = self._earlier(manifest.run_id)
        jobs = plan_jobs(prepared, targets, manifest.repeats, earlier)
        jobs.sort(key=lambda job: job.saved is None)  # finish saved answers first
        done = sum(is_done(r) for r in earlier.values())
        if progress:
            progress.on_start(total=len(jobs) + done, already_done=done)
        skipped: dict[str, str] = {}
        try:
            await self._run_jobs(manifest, jobs, progress, skipped)
        except RunAbort as exc:
            exc.run_id = manifest.run_id  # finished results are stored; --resume continues
            raise
        finally:
            if skipped != manifest.skipped_models:
                manifest = manifest.model_copy(update={"skipped_models": skipped})
                self._store.create_run(manifest)
        results = latest_per_key(self._store.load_results(manifest.run_id))
        return RunOutcome(manifest, summarize_run(manifest, results), results)

    def _earlier(self, run_id: str) -> dict[CaseKey, CaseResult]:
        """The latest stored result of each (case, target, repeat)."""
        return {r.key: r for r in latest_per_key(self._store.load_results(run_id))}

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
            label=request.label,
            system_prompt=request.system_prompt,
        )
        self._store.create_run(manifest)
        return manifest

    def _resume_manifest(self, request: RunRequest) -> RunManifest:
        if not request.run_id:
            raise ConfigError("--resume needs the run id / run directory to continue")
        return self._store.load_manifest(request.run_id)

    async def _run_jobs(
        self,
        manifest: RunManifest,
        jobs: list[_Job],
        progress: ProgressListener | None,
        skipped: dict[str, str],
    ) -> None:
        """Run every job. Fills `skipped` with targets the breaker stopped, and why."""
        semaphore = asyncio.Semaphore(self._concurrency)
        aborted: list[RunAbort] = []

        async def run_one(job: _Job) -> None:
            async with semaphore:
                if aborted:
                    return  # a cap or paid-tier stop happened: start nothing new
                if job.saved is None and job.target.name in skipped:
                    return
                try:
                    result = await self._one_result(job, manifest.system_prompt)
                except ModelSkipped as exc:
                    skipped.setdefault(job.target.name, exc.why)
                    return
                except RunAbort as exc:
                    aborted.append(exc)
                    return
            self._store.append(manifest.run_id, result)
            if progress:
                progress.on_result(result)

        await asyncio.gather(*(run_one(job) for job in jobs))
        if aborted:
            raise aborted[0]

    async def _one_result(self, job: _Job, system_prompt: str | None) -> CaseResult:
        if job.saved is None:
            return await self._executor.execute(job.prepared, job.target, job.repeat, system_prompt)
        grades = await finish_grades(job.prepared, job.saved)
        return job.saved.model_copy(update={"grades": grades})

    def plan(self, request: RunRequest) -> dict[str, tuple[int, int]]:
        """Dry run: {target: (target requests, judge requests)} still to do. Calls nothing.

        Counts first attempts; retries and judge JSON re-asks add more, cache hits fewer.
        """
        if request.resume:
            manifest = self._resume_manifest(request)
            pack_ref, repeats = manifest.pack_ref, manifest.repeats
            names = _chosen(request, manifest)
            earlier = self._earlier(manifest.run_id)
        else:
            pack_ref, names, repeats = request.pack_ref, list(request.target_names), request.repeats
            earlier = {}
        _, prepared = self._validator.prepare(pack_ref)
        planned: dict[str, tuple[int, int]] = {}
        for name in names:
            calls = judge = 0
            for item in prepared:
                judged = sum(1 for spec, _ in item.graders if spec.type == JUDGE_GRADER)
                for repeat in range(repeats):
                    key = CaseKey(case_id=item.case.id, target=name, repeat=repeat)
                    before = earlier.get(key)
                    if before is None or not is_done(before):
                        if before is None or before.error is not None:
                            calls += item.case.turns
                        judge += judged
            planned[name] = (calls, judge)
        return planned
