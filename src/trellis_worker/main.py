"""Starts a worker for the local client store."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Mapping

import httpx

from trellis_app.container import AppContainer
from trellis_app.domain.models import Job
from trellis_worker.engine import JobRunner
from trellis_worker.worker import Worker


def build_worker(
    app: AppContainer,
    env: Mapping[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Worker:
    """A worker over the app's store, with the shared usage ledger."""

    def runner(job: Job) -> JobRunner:
        return JobRunner(
            app.store,
            app.secrets,
            app.budget(f"client-{job.run_id}"),
            env if env is not None else os.environ,
            app.clock,
            app.usage_dir,
            transport,
        )

    return Worker(app.store, runner, app.clock, housekeeping=app.data.expire_old_answers)


def run(app: AppContainer, once: bool = False) -> None:
    """Work until stopped, or through what can run now."""

    async def go() -> None:
        worker = build_worker(app)
        if not once:
            await worker.run_forever()
        while await worker.run_once():
            pass

    asyncio.run(go())
