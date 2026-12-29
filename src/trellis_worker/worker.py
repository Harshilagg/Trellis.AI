"""The worker loop: claim a job, run it, report how it ended."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from trellis_app.domain.models import OPEN_STATES, Job, JobState
from trellis_app.ports import WorkerStore
from trellis_core.domain.enums import Verdict
from trellis_core.domain.errors import TrellisError
from trellis_core.domain.results import CaseResult
from trellis_core.ports.evaluation import Clock
from trellis_worker.engine import Ending, JobRunner

logger = logging.getLogger(__name__)

STALE_AFTER = timedelta(seconds=60)  # a silent worker has crashed; another may take its job
HOUSEKEEPING_EVERY = timedelta(hours=1)


class _Tracker:
    """ProgressListener that saves the numbers after every answer."""

    def __init__(self, store: WorkerStore, worker: str, job: Job, clock: Clock) -> None:
        self._store = store
        self._worker = worker
        self._clock = clock
        self.job = job

    def _save(self, **changes: object) -> None:
        self.job = self.job.model_copy(update=changes)
        self._store.update_job(self._worker, self.job)

    def on_start(self, total: int, already_done: int) -> None:
        """Called once, with what is left to do."""
        self._save(
            total=total, done=already_done, done_at_start=already_done, errors=0,
            not_answered=0, started_at=self._clock.now(),
        )  # fmt: skip

    def on_result(self, result: CaseResult) -> None:
        """Called after each saved answer."""
        self._save(
            done=self.job.done + 1,
            errors=self.job.errors + (result.verdict is Verdict.ERROR),
            not_answered=self.job.not_answered + (result.verdict is Verdict.NOT_ANSWERED),
        )


class Worker:
    """Runs one job at a time. Knows only the WorkerStore port, so it can move elsewhere."""

    def __init__(
        self,
        store: WorkerStore,
        runner: Callable[[Job], JobRunner],
        clock: Clock,
        housekeeping: Callable[[], object] = lambda: None,
        beat_s: float = 3.0,
        idle_s: float = 2.0,
    ) -> None:
        """runner: a fresh JobRunner per job, so budgets are read again."""
        self.name = f"worker_{uuid.uuid4().hex[:8]}"
        self._store = store
        self._runner = runner
        self._clock = clock
        self._housekeeping = housekeeping
        self._cleaned: datetime | None = None
        self._beat_s = beat_s
        self._idle_s = idle_s

    async def run_forever(self) -> None:
        """Until the process is stopped. A job in progress goes back to the queue."""
        while True:
            try:
                worked = await self.run_once()
            except TrellisError as exc:  # e.g. the store is busy: wait, then go on
                logger.warning("worker: %s", exc)
                worked = False
            if not worked:
                await asyncio.sleep(self._idle_s)

    async def run_once(self) -> bool:
        """Do one job, if there is one."""
        now = self._clock.now()
        self._store.heartbeat(self.name, None, now)
        if self._cleaned is None or now - self._cleaned >= HOUSEKEEPING_EVERY:
            self._cleaned = now
            self._housekeeping()
        job = self._store.claim_job(self.name, now, now - STALE_AFTER)
        if job is None:
            return False
        tracker = _Tracker(self._store, self.name, job, self._clock)
        work = asyncio.create_task(self._work(job, tracker))
        try:
            while not work.done():
                await asyncio.wait({work}, timeout=self._beat_s)
                if not self._store.heartbeat(self.name, job, self._clock.now()):
                    break  # cancelled, deleted or taken over
            if work.done():
                self._save(tracker.job, work.result())
                return True
        except asyncio.CancelledError:
            await self._stop(work)
            self._save(tracker.job, Ending(JobState.QUEUED))
            raise
        await self._stop(work)
        return True

    async def _stop(self, work: asyncio.Task[Ending]) -> None:
        work.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await work

    async def _work(self, job: Job, tracker: _Tracker) -> Ending:
        try:
            return await self._runner(job).run(job, tracker)
        except TrellisError as exc:
            return Ending(JobState.FAILED, str(exc))
        except Exception as exc:  # a bug must not stop the worker, or leave the job running
            logger.error("job %s: unexpected %s", job.id, type(exc).__name__)
            return Ending(JobState.FAILED, f"unexpected error in Trellis ({type(exc).__name__})")

    def _save(self, job: Job, ending: Ending) -> None:
        over = ending.state not in OPEN_STATES
        self._store.update_job(
            self.name,
            job.model_copy(
                update={
                    "state": ending.state,
                    "message": ending.message,
                    "resume_at": ending.resume_at,
                    "finished_at": self._clock.now() if over else None,
                }
            ),
        )
