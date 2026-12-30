"""Runs one job with the shared engine and says how it ended."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from trellis_app.adapters.client_target import attempts, build_target, reset_system
from trellis_app.domain.errors import TargetDown
from trellis_app.domain.models import Job, JobState, Run
from trellis_app.domain.redaction import clean_text
from trellis_app.ports import SecretStore, WorkerStore
from trellis_core.config.settings import AppConfig, RunConfig, apply_models_file
from trellis_core.container import EngineContainer
from trellis_core.domain.errors import DailyCapReached, RunAbort
from trellis_core.domain.results import CaseResult, JudgeIdentity
from trellis_core.engine.case_executor import CaseExecutor
from trellis_core.engine.run_evaluation import RunEvaluation, RunOutcome, RunRequest
from trellis_core.engine.validate_pack import ValidatePack
from trellis_core.graders import JUDGED_CLAIMS, LLM_JUDGE
from trellis_core.guard.llm_guard import (
    Budget,
    GuardedTransport,
    append_run_log,
    provider_keys,
    verify_free,
)
from trellis_core.guard.llm_models import LLM
from trellis_core.judges.claims_judge import CLAIMS_VERSION
from trellis_core.judges.openai_judge import POINTS_VERSION
from trellis_core.ports.evaluation import Clock, ProgressListener
from trellis_core.ports.evaluation import Target as EngineTarget
from trellis_core.targets.cost import ApproxTokenCounter, PriceTableCostEstimator
from trellis_core.targets.retry import RetryingTarget
from trellis_worker.capped_target import CappedTarget, count_request
from trellis_worker.results import RunStore

CONCURRENCY = 2  # gentle on a client's system; models are paced by the guard anyway
SHORTEST_PAUSE = timedelta(minutes=1)


@dataclass(frozen=True)
class Ending:
    """How a stretch of work ended."""

    state: JobState
    message: str = ""
    resume_at: datetime | None = None


class JobRunner:
    """Runs a job until it is done, paused or failed. Safe to repeat: finished answers stay."""

    def __init__(
        self,
        store: WorkerStore,
        secrets: SecretStore,
        budget: Budget,
        env: Mapping[str, str],
        clock: Clock,
        usage_dir: Path,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """transport: replaces the network (tests)."""
        self._store = store
        self._secrets = secrets
        self._budget = budget
        self._env = env
        self._clock = clock
        self._usage_dir = usage_dir
        self._transport = transport

    async def run(self, job: Job, progress: ProgressListener) -> Ending:
        """Work until the job is done, or has to wait."""
        run = self._store.run(job.workspace_id, job.run_id)
        spec = run.spec
        if refused := self._refused(run):
            why = f"your data may no longer be sent to {', '.join(refused)}"
            return Ending(JobState.FAILED, f"{why}; see the data settings")
        judge = self._budget.models.get(run.judge) if run.judge else None
        chosen = [self._budget.models.get(m) for m in spec.models] + ([judge] if judge else [])
        try:
            async with self._engine(run, chosen) as (engine, targets, results):
                identity = engine.judge()
                use_case = RunEvaluation(
                    validator=ValidatePack(results, engine.build_grader),
                    store=results,
                    resolve_target=lambda name: targets.get(name) or engine.target(name),
                    executor=CaseExecutor(
                        ApproxTokenCounter(), PriceTableCostEstimator({}), self._clock
                    ),
                    clock=self._clock,
                    concurrency=CONCURRENCY,
                    judge_identity=self._identity(run, identity.identity) if identity else None,
                )
                started = self._store.manifest(run.workspace_id, run.id) is not None
                outcome = await use_case.execute(
                    RunRequest(
                        pack_ref=run.id,
                        target_names=() if started else tuple(run.subjects),
                        repeats=spec.repeats,
                        run_id=run.id,
                        resume=started,
                        label=spec.release_label,
                        system_prompt=run.system_prompt,
                    ),
                    progress,
                )
        except DailyCapReached as exc:
            return self._paused(self._when(exc, chosen), str(exc))
        except TargetDown as exc:
            state = JobState.TARGET_UNAVAILABLE if exc.unavailable else JobState.FAILED
            return Ending(state, clean_text(str(exc)))
        except RunAbort as exc:  # billing message or a model that isn't approved: never retry
            return Ending(JobState.FAILED, str(exc))
        finally:
            append_run_log(self._usage_dir / "runs.jsonl", self._budget)
        return self._finish(outcome, judge)

    def _identity(self, run: Run, judge: JudgeIdentity) -> JudgeIdentity:
        """The judge and the prompts this run needs: for points, whole rubrics and claims."""
        cases = self._store.run_cases(run.workspace_id, run.id).cases
        graders = [g for case in cases for g in case.graders]
        asked = [g.params for g in graders if g.type == LLM_JUDGE]
        used = [POINTS_VERSION] if any("points" in p for p in asked) else []
        if any("rubric" in p for p in asked) or not used:
            used.append(judge.prompt_version)
        if any(g.type == JUDGED_CLAIMS for g in graders):
            used.append(CLAIMS_VERSION)
        return judge.model_copy(update={"prompt_version": ", ".join(used)})

    def _refused(self, run: Run) -> list[str]:
        """Checked again here: the client or the config may have changed since the run started."""
        models = self._budget.models
        names = [*run.spec.models, *([run.judge] if run.judge else [])]
        used = sorted({models.get(name).provider for name in names})
        fit = {n for n in used if models.providers[n].no_training_terms is not None}
        allowed = self._store.allowed_providers(run.workspace_id) & fit
        return run.model_copy(update={"providers": used}).refused_providers(allowed)

    @asynccontextmanager
    async def _engine(
        self, run: Run, chosen: Sequence[LLM]
    ) -> AsyncIterator[tuple[EngineContainer, dict[str, EngineTarget], RunStore]]:
        """The engine behind the cost guard, with the client's system if there is one."""
        models = self._budget.models
        judge = models.get(run.judge) if run.judge else None
        config = apply_models_file(AppConfig(), models, judge)
        # the judge's notes can quote answers, so they are kept in memory, not in a cache file
        config = config.model_copy(update={"run": RunConfig(cache_path=Path(":memory:"))})
        verified = await verify_free(models, chosen, self._env, self._transport) if chosen else {}
        keys = provider_keys(models, self._env) if chosen else {}
        fake = self._transport
        guard = GuardedTransport(
            self._budget, verified, keys=keys,
            inner=(lambda: fake) if fake else httpx.AsyncHTTPTransport,
        )  # fmt: skip
        target = None
        key = None
        if run.spec.target_id:
            target = self._store.target(run.workspace_id, run.spec.target_id)
            key = self._secrets.get(run.workspace_id, target.id)
        results = RunStore(
            self._store,
            run.workspace_id,
            target.store_traces if target else True,
            [key] if key else [],
        )
        async with EngineContainer(
            config,
            env=self._env,
            no_judge=judge is None,
            clock=self._clock,
            transport=guard,
            clean=lambda text: clean_text(text, [key] if key else []),
        ) as engine:
            if target is None:
                yield engine, {}, results
                return
            async with httpx.AsyncClient(timeout=target.timeout_s, transport=guard) as client:
                # keep the name the run started with, even if the target was renamed since
                named = target.model_copy(update={"name": run.subjects[0]})
                if target.reset_url and not self._has_answers(run):
                    count_request(self._store, named, self._clock)
                    await reset_system(named, key, client)
                capped = CappedTarget(
                    build_target(named, key, client), named, self._store, self._clock
                )
                asked = RetryingTarget(
                    capped, max_attempts=attempts(target), timeout_s=target.timeout_s
                )
                yield engine, {asked.name: asked}, results

    def _has_answers(self, run: Run) -> bool:
        """A reset in the middle of a run would undo what its finished cases did."""
        return any(r.error is None for r in self._store.results(run.workspace_id, run.id))

    # ------------------------------------------------------------ how it ended

    def _when(self, exc: DailyCapReached, chosen: Sequence[LLM]) -> datetime:
        if exc.retry_after_s:
            return self._clock.now() + timedelta(seconds=exc.retry_after_s)
        for llm in chosen:
            if llm.name == exc.model:
                return self._budget.free_at(llm)
        return self._clock.now() + timedelta(hours=1)

    def _finish(self, outcome: RunOutcome, judge: LLM | None) -> Ending:
        if skipped := outcome.manifest.skipped_models:
            when = max(self._budget.free_at(self._budget.models.get(m)) for m in skipped)
            return self._paused(when, "; ".join(f"{m}: {why}" for m, why in skipped.items()))
        waiting = [r for r in outcome.results if r.awaiting_judge or r.awaiting_check]
        if waiting and judge is not None:
            free = self._budget.free_at(judge)
            if free > self._budget.ledger.now():  # else the judge is there but fails
                return self._paused(free, f"{len(waiting)} answers wait for the judge's limit")
        errors = [r for r in outcome.results if r.error is not None]
        if errors and len(errors) == len(outcome.results):
            down = all(r.unavailable for r in errors)
            state = JobState.TARGET_UNAVAILABLE if down else JobState.FAILED
            return Ending(state, f"every request failed: {_first(errors)}")
        notes = []
        if missing := [r for r in errors if r.unavailable]:
            notes.append(
                f"{len(missing)} cases not answered, because the system was unavailable, "
                f"for example: {_first(missing)}"
            )
        if wrong := [r for r in errors if not r.unavailable]:
            notes.append(f"{len(wrong)} requests failed, for example: {_first(wrong)}")
        if waiting:
            notes.append(f"{len(waiting)} answers could not be judged")
        return Ending(JobState.DONE, "; ".join(notes))

    def _paused(self, when: datetime, why: str) -> Ending:
        return Ending(JobState.PAUSED, why, max(when, self._clock.now() + SHORTEST_PAUSE))


def _first(errors: Sequence[CaseResult]) -> str:
    return clean_text(errors[0].error or "")[:300]
