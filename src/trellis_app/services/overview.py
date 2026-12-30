"""Summaries for the first page and for one system. They only combine what other services know."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from trellis_app.domain.models import (
    OPEN_STATES,
    AuditEvent,
    ChosenCheck,
    Context,
    HistoryPoint,
    Overview,
    PackUse,
    Run,
    RunView,
    SystemSummary,
)
from trellis_app.ports import ClientStore
from trellis_app.services.results import ResultService
from trellis_app.services.runs import RunService
from trellis_app.services.targets import TargetService

RECENT = 5
LOOK_BACK = 5000  # audit entries searched for one system


class OverviewService:
    """What needs attention, and how each system is doing."""

    def __init__(
        self, store: ClientStore, targets: TargetService, runs: RunService, results: ResultService
    ) -> None:
        self._store = store
        self._targets = targets
        self._runs = runs
        self._results = results

    def overview(self, ctx: Context) -> Overview:
        """Every system with its latest score, and the latest runs."""
        runs = self._runs.all(ctx)
        left = {u.target_id: u.left for u in self._targets.usage(ctx)}
        systems = []
        for target in self._targets.all(ctx):
            mine = [r for r in runs if r.run.spec.target_id == target.id]
            latest, previous = _last_two(self._results.history(ctx, target_id=target.id))
            systems.append(
                SystemSummary(
                    target=target, left_today=left[target.id], runs=len(mine),
                    open_run=_first_open(mine), latest=latest, previous=previous,
                )
            )  # fmt: skip
        return Overview(
            systems=systems,
            runs=runs[:RECENT],
            client_packs=len(self._store.packs(ctx.workspace_id)),
        )

    def packs_of(self, ctx: Context, target_id: str) -> list[PackUse]:
        """The sets of cases a system was run on, the last used first."""
        self._targets.get(ctx, target_id)
        known = {p.id for p in self._store.packs(ctx.workspace_id)}
        groups: dict[tuple[str, str | None, int | None], list[Run]] = defaultdict(list)
        for run in self._store.runs(ctx.workspace_id):  # newest first
            if run.spec.target_id == target_id:
                chosen = run.spec.client_pack
                pack, version = (chosen.pack_id, chosen.version) if chosen else (None, None)
                groups[(run.pack_name, pack, version)].append(run)
        return [
            PackUse(
                pack_name=name, pack_id=pack if pack in known else None, version=version,
                cases=runs[0].cases, runs=len(runs), last_run_id=runs[0].id,
                last_at=runs[0].created_at,
            )
            for (name, pack, version), runs in groups.items()
        ]  # fmt: skip

    def activity(self, ctx: Context, target_id: str, limit: int) -> list[AuditEvent]:
        """What people did with one system, newest first."""
        target = self._targets.get(ctx, target_id)
        found = [
            e
            for e in self._store.audit(ctx.workspace_id, LOOK_BACK)
            if _is_about(e, target.id, target.name)
        ]
        return found[:limit]


def _is_about(event: AuditEvent, target_id: str, name: str) -> bool:
    if "target_id" in event.detail:
        return event.detail["target_id"] == target_id
    # written before the id was stored
    return name in (event.detail.get("target"), event.detail.get("subjects"))


def _measures(point: HistoryPoint) -> tuple[str, list[ChosenCheck]]:
    return point.fingerprint, sorted(point.counted, key=lambda c: c.check)


def _first_open(runs: Sequence[RunView]) -> RunView | None:
    return next((r for r in runs if r.progress.state in OPEN_STATES), None)


def _last_two(history: Sequence[HistoryPoint]) -> tuple[HistoryPoint | None, HistoryPoint | None]:
    """The latest score, and the one before it with the same cases and the same scoring."""
    if not history:
        return None, None
    latest = history[-1]
    same = [p for p in history[:-1] if _measures(p) == _measures(latest)]
    return latest, same[-1] if same else None
