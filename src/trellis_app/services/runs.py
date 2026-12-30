"""Plan, start and follow runs."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import timedelta

from pydantic import ValidationError

from trellis_app.domain.client_cases import JUDGE, fingerprint
from trellis_app.domain.errors import Conflict, Invalid
from trellis_app.domain.estimates import days_needed, for_models, in_words
from trellis_app.domain.models import (
    ACTS,
    OPEN_STATES,
    CatalogueRow,
    ChosenCheck,
    Context,
    Environment,
    Estimate,
    Job,
    JobState,
    ModelInfo,
    Progress,
    RequestEstimate,
    Run,
    RunSpec,
    RunView,
    Target,
    new_id,
)
from trellis_app.ports import CaseLibrary, ClientStore, ModelBudgets
from trellis_app.services.audit import Audit
from trellis_app.services.checks import CheckService
from trellis_app.services.packs import PackService
from trellis_app.services.targets import NOT_READY
from trellis_core.domain.cases import TestCase, TestPack
from trellis_core.ports.evaluation import Clock

WORKER_SILENT = timedelta(seconds=60)
SAMPLE_NAME = "BFSI India sample v0"
NOT_ALLOWED = (
    "your data may not be sent to {}. Allow the provider in the data settings, if its terms permit "
    "that, or run without the judge and with your own system"
)


@dataclass(frozen=True)
class _Plan:
    """A checked run spec."""

    target: Target | None
    models: list[ModelInfo]
    cases: list[TestCase]
    pack_name: str
    system_prompt: str | None
    judge: ModelInfo | None

    @property
    def outside(self) -> list[ModelInfo]:
        """Every outside model the run uses."""
        return [*self.models, *([self.judge] if self.judge else [])]


class RunService:
    """Turns a RunSpec into a queued job. The worker does the rest."""

    def __init__(
        self,
        store: ClientStore,
        packs: PackService,
        library: CaseLibrary,
        budgets: ModelBudgets,
        audit: Audit,
        clock: Clock,
        ready: CheckService,
    ) -> None:
        self._store = store
        self._packs = packs
        self._library = library
        self._budgets = budgets
        self._audit = audit
        self._clock = clock
        self._ready = ready

    # ------------------------------------------------------------ what can be chosen

    def catalogue(self) -> list[CatalogueRow]:
        """Trellis' tasks, with the number of cases a client can run."""
        return self._library.catalogue()

    def models(self) -> list[ModelInfo]:
        """The free models, with what is left today."""
        return self._budgets.models()

    def judge(self, client_data: bool = True) -> ModelInfo | None:
        """The judge, with what is left today."""
        return self._budgets.judge(client_data)

    # ------------------------------------------------------------ planning

    def _plan(self, ctx: Context, spec: RunSpec) -> _Plan:
        target = self._store.target(ctx.workspace_id, spec.target_id) if spec.target_id else None
        cases, names = self._choose_cases(ctx, spec)
        self._ready.verify(self._checks(ctx, spec))
        system_prompt = spec.system_prompt or (target.system_prompt if target else None)
        context = spec.context or (target.context if target else None)
        if target is not None:
            if not target.is_ready:
                raise Invalid(NOT_READY.format(target.name))
            for slot, value in (("system_prompt", system_prompt), ("context", context)):
                if value and not target.has_slot(slot):
                    raise Invalid(f"this target's request_template has no {{{slot}}} slot")
            if not target.keeps_conversation and any(c.follow_ups for c in cases):
                raise Invalid(
                    "some cases have several turns, but this target's request_template has no "
                    "{history} or {session_id} slot, so it can't follow a conversation"
                )
        if context:
            cases = [c.model_copy(update={"context": [context, *c.context]}) for c in cases]
        known = {m.name: m for m in self._budgets.models()} if spec.models else {}
        if unknown := [m for m in spec.models if m not in known]:
            raise Invalid(f"unknown models: {', '.join(unknown)}")
        models = [known[m] for m in spec.models]
        judge = self._budgets.judge(spec.holds_client_data) if spec.judge else None
        if spec.judge and judge is None:
            raise Invalid("no judge is configured for this run; run without it")
        if no_key := [m.name for m in (*models, *([judge] if judge else [])) if not m.ready]:
            raise Invalid(f"{', '.join(no_key)} has no key yet: add it to .env and start again")
        if judge is not None and (same := [m.name for m in models if m.maker == judge.maker]):
            raise Invalid(
                f"the judge ({judge.name}) can't grade {', '.join(same)}: same maker. Leave out "
                "that model, or run without the judge"
            )
        return _Plan(target, models, cases, " + ".join(names), system_prompt, judge)

    def _checks(self, ctx: Context, spec: RunSpec) -> list[ChosenCheck]:
        """The ready-made checks of the run: its own choice, or that of the client pack."""
        if spec.checks is not None:
            return spec.checks
        pack = spec.client_pack
        return self._packs.get(ctx, pack.pack_id).checks if pack else []

    def _choose_cases(self, ctx: Context, spec: RunSpec) -> tuple[list[TestCase], list[str]]:
        cases: list[TestCase] = []
        names: list[str] = []
        if spec.client_pack is not None:
            pack = self._packs.get(ctx, spec.client_pack.pack_id)
            version = spec.client_pack.version
            if version is None:
                cases += self._packs.accepted(ctx, pack.id)
            else:
                cases += self._packs.version_cases(ctx, pack.id, version)
            names.append(pack.name)
        if spec.trellis:
            found = self._library.choose(spec.trellis)
            if not found:
                raise Invalid("there are no cases there yet; choose another part of the catalogue")
            cases += found
            parts = [" ".join(p for p in (c.subsector, c.task) if p) for c in spec.trellis]
            part = "" if "" in parts else f": {', '.join(parts).replace('_', ' ')}"
            names.append(SAMPLE_NAME + part)
        if spec.max_cases is not None and len(cases) > spec.max_cases:
            # the same spread-out sample every time, not just the first topics
            ranked = sorted(cases, key=lambda c: hashlib.sha256(c.id.encode()).hexdigest())
            keep = {c.id for c in ranked[: spec.max_cases]}
            cases = [c for c in cases if c.id in keep]
        try:
            TestPack(name="check", cases=cases)
        except ValidationError:
            raise Invalid("a client case has the same id as a sample case; rename it") from None
        return cases, names

    def _refused(self, ctx: Context, spec: RunSpec, plan: _Plan) -> list[str]:
        """Models of this run whose provider may not see this client's data."""
        if not spec.holds_client_data:
            return []
        allowed = self._allowed(ctx)
        return [f"{m.name} at {m.provider}" for m in plan.outside if m.provider not in allowed]

    def _allowed(self, ctx: Context) -> frozenset[str]:
        """What the client allowed, as far as the providers' terms still permit it."""
        fit = {p.name for p in self._budgets.providers() if p.can_be_allowed}
        return self._store.allowed_providers(ctx.workspace_id) & fit

    def estimate(self, ctx: Context, spec: RunSpec) -> Estimate:
        """What the run would take. Sends nothing."""
        return self._estimate(ctx, spec, self._plan(ctx, spec))

    def _estimate(self, ctx: Context, spec: RunSpec, plan: _Plan) -> Estimate:
        requests = sum(c.turns for c in plan.cases) * spec.repeats
        checks = self._checks(ctx, spec)
        judged = sum(g.type == JUDGE for c in plan.cases for g in c.graders)
        judged = (judged + self._ready.requests(plan.cases, checks)) * spec.repeats
        by_ai = self._ready.ai_names(checks)
        lines: list[RequestEstimate] = []
        warnings: list[str] = []
        subjects = len(plan.models) or 1
        if plan.target is not None:
            t = plan.target
            asked = requests + (t.reset_url is not None)
            used = self._store.requests_today(ctx.workspace_id, t.id, self._clock.now())
            left = max(0, t.daily_request_cap - used)
            lines.append(
                RequestEstimate(
                    name=t.name, purpose="target",
                    requests=asked, left_today=left, daily_limit=t.daily_request_cap,
                    days=days_needed(asked, left, t.daily_request_cap),
                )
            )  # fmt: skip
            if t.environment is Environment.PRODUCTION:
                warnings.append(f"{t.name} is a production system: it gets {asked} requests")
            if t.kind in ACTS:
                warnings.append(f"{t.name} can act: use test accounts, not real customers' data")
                if not t.reset_url:
                    warnings.append(
                        f"{t.name} keeps what earlier runs changed, so scores can differ: set "
                        '"Reset before each run" in its connection settings'
                    )
            if t.reset_url:
                warnings.append(f"{t.name} is reset before the first question: {t.reset_in_words}")
        judge = plan.judge
        planned = [(m, requests, "model") for m in plan.models]
        if judge is not None and judged:
            planned.append((judge, judged * subjects, "judge"))
        lines += for_models(planned)  # type: ignore[arg-type]
        if not spec.judge and (
            skipped := sum(all(g.type == JUDGE for g in c.graders) for c in plan.cases)
        ):
            warnings.append(f"{skipped} cases can only be graded by the judge and will be skipped")
        if by_ai and not spec.judge:
            warnings.append(f"these checks need the AI grader, which is off: {', '.join(by_ai)}")
        if spec.holds_client_data and plan.outside:
            what = "questions" if plan.judge is None else "questions and answers"
            if by_ai and plan.judge is not None:
                what = "whole conversations, the passages your system found and its steps"
            names = ", ".join(f"{m.name} at {m.provider}" for m in plan.outside)
            warnings.append(f"your {what} will be sent to outside models: {names}")
        if refused := self._refused(ctx, spec, plan):
            warnings.append(f"this run can't start: {NOT_ALLOWED.format(', '.join(refused))}")
        answers = len(plan.cases) * spec.repeats * subjects
        return Estimate(
            cases=len(plan.cases), answers=answers, requests=lines,
            days=max(line.days for line in lines), in_words=in_words(answers, lines),
            warnings=warnings,
        )  # fmt: skip

    # ------------------------------------------------------------ running

    def start(self, ctx: Context, spec: RunSpec) -> RunView:
        """Freeze the cases and queue the run."""
        plan = self._plan(ctx, spec)
        self._estimate(ctx, spec, plan)  # the same checks as the estimate the client saw
        if refused := self._refused(ctx, spec, plan):
            raise Conflict(NOT_ALLOWED.format(", ".join(refused)))
        if spec.client_pack is not None and spec.client_pack.version is None:
            version = self._packs.freeze(ctx, spec.client_pack.pack_id).version
            chosen = spec.client_pack.model_copy(update={"version": version})
            spec = spec.model_copy(update={"client_pack": chosen})
        checks = self._checks(ctx, spec)
        spec = spec.model_copy(update={"checks": checks})
        # added after the fingerprint is made: they are not part of what a case asks
        graded = TestPack(name=plan.pack_name, cases=self._ready.add_to(plan.cases, checks))
        now = self._clock.now()
        subjects = [plan.target.name] if plan.target else [m.name for m in plan.models]
        run = Run(
            id=new_id("run"), workspace_id=ctx.workspace_id, user_id=ctx.user_id, spec=spec,
            subjects=subjects,
            pack_name=plan.pack_name, fingerprint=fingerprint(plan.cases), cases=len(plan.cases),
            answers=len(plan.cases) * spec.repeats * len(subjects),
            system_prompt=plan.system_prompt, judge=plan.judge.name if plan.judge else None,
            providers=sorted({m.provider for m in plan.outside}), created_at=now,
        )  # fmt: skip
        job = Job(
            id=new_id("job"),
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            run_id=run.id,
            total=run.answers,
            created_at=now,
        )
        self._store.save_run(run, graded, job)
        sent = ", ".join(run.providers) if spec.holds_client_data else ""
        self._audit.record(
            ctx, "start run", run=run.id, subjects=", ".join(subjects),
            client_data_sent_to=sent or "no outside model", **_about(run),
        )  # fmt: skip
        return self._view(run, job)

    def cancel(self, ctx: Context, run_id: str) -> RunView:
        """Stop a run. Answers so far are kept."""
        run, job = (
            self._store.run(ctx.workspace_id, run_id),
            self._store.job(ctx.workspace_id, run_id),
        )
        stopped = job.model_copy(
            update={
                "state": JobState.CANCELLED, "message": "cancelled", "resume_at": None,
                "finished_at": self._clock.now(),
            }
        )  # fmt: skip
        if not self._store.change_state(ctx.workspace_id, run_id, set(OPEN_STATES), stopped):
            raise Conflict("this run is already over")
        self._audit.record(ctx, "cancel run", run=run_id, **_about(run))
        return self._view(run, stopped)

    def stop_disallowed(self, ctx: Context) -> list[str]:
        """Cancel open runs that would send data to a provider that is no longer allowed."""
        allowed = self._allowed(ctx)
        stopped = []
        for run in self._store.runs(ctx.workspace_id):
            if not run.refused_providers(allowed):
                continue
            if self._store.job(ctx.workspace_id, run.id).state in OPEN_STATES:
                self.cancel(ctx, run.id)
                stopped.append(run.id)
        return stopped

    def resume(self, ctx: Context, run_id: str) -> RunView:
        """Queue a stopped run again. Only what is missing, or ended in an error, is asked."""
        run, job = (
            self._store.run(ctx.workspace_id, run_id),
            self._store.job(ctx.workspace_id, run_id),
        )
        if job.state is JobState.DONE and not (job.errors or job.not_answered):
            raise Conflict("this run is complete")
        if run.spec.target_id:
            self._store.target(ctx.workspace_id, run.spec.target_id)  # it may have been removed
        if refused := run.refused_providers(self._allowed(ctx)):
            raise Conflict(NOT_ALLOWED.format(", ".join(refused)))
        queued = job.model_copy(
            update={
                "state": JobState.QUEUED, "message": "", "resume_at": None, "finished_at": None,
            }
        )  # fmt: skip
        allowed = set(JobState) - {JobState.QUEUED, JobState.RUNNING}
        if not self._store.change_state(ctx.workspace_id, run_id, allowed, queued):
            raise Conflict("this run is already queued or running")
        self._audit.record(ctx, "resume run", run=run_id, **_about(run))
        return self._view(run, queued)

    def all(self, ctx: Context) -> list[RunView]:
        """Newest first."""
        return [
            self._view(r, self._store.job(ctx.workspace_id, r.id))
            for r in self._store.runs(ctx.workspace_id)
        ]

    def get(self, ctx: Context, run_id: str) -> RunView:
        """One run."""
        return self._view(
            self._store.run(ctx.workspace_id, run_id), self._store.job(ctx.workspace_id, run_id)
        )

    # ------------------------------------------------------------ progress

    def worker_alive(self) -> bool:
        """Whether a worker has been seen lately."""
        seen = self._store.worker_seen()
        return seen is not None and self._clock.now() - seen < WORKER_SILENT

    def _view(self, run: Run, job: Job) -> RunView:
        finish = None
        fresh = job.done - job.done_at_start
        if job.state is JobState.RUNNING and job.started_at is not None and fresh > 0:
            now = self._clock.now()
            finish = now + (now - job.started_at) / fresh * max(0, job.total - job.done)
        return RunView(
            run=run,
            progress=Progress(
                state=job.state, message=job.message, next_step=self._next_step(job),
                total=job.total, done=job.done, errors=job.errors,
                not_answered=job.not_answered, resume_at=job.resume_at, estimated_finish=finish,
            ),
        )  # fmt: skip

    def _next_step(self, job: Job) -> str:
        if job.state in OPEN_STATES and not self.worker_alive():
            return "No worker is running. Start one with: trellis app worker"
        return {
            JobState.QUEUED: "Waiting for its turn; it starts by itself.",
            JobState.RUNNING: "You can close this page; the run goes on.",
            JobState.PAUSED: "It goes on by itself when the limit frees up. Keep the worker on.",
            JobState.DONE: "Resume to ask the missing cases again, or read the results."
            if job.errors or job.not_answered
            else "Read the results, compare with another run, or export a report.",
            JobState.FAILED: "Fix the problem, test the connection, then resume.",
            JobState.TARGET_UNAVAILABLE: "Check that your system is running and test the "
            "connection, then resume. Finished answers are kept.",
            JobState.CANCELLED: "Resume to go on from here. Finished answers are kept.",
        }[job.state]


def _about(run: Run) -> dict[str, str]:
    """The system of a run, for its activity list."""
    return {"target_id": run.spec.target_id} if run.spec.target_id else {}
