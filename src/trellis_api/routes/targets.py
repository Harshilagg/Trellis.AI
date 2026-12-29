"""Targets."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import Field

from trellis_api.auth import App, Signed
from trellis_app.domain.models import (
    ConnectionTest,
    HistoryPoint,
    PackUse,
    PlaygroundReply,
    Target,
    TargetInput,
    TargetUsage,
)
from trellis_core.domain.cases import Frozen

router = APIRouter(prefix="/targets", tags=["targets"])


class NewTarget(Frozen):
    """A target and, separately, its key."""

    target: TargetInput
    key: str | None = Field(default=None, max_length=10_000)


class Key(Frozen):
    """A replacement key."""

    key: str = Field(min_length=1, max_length=10_000)


class Question(Frozen):
    """One question for the playground."""

    question: str = Field(min_length=1, max_length=20_000)


@router.get("")
def list_targets(ctx: Signed, app: App) -> list[Target]:
    """All targets. `has_key` says whether a key is saved; the key itself is never returned."""
    return app.targets.all(ctx)


@router.post("", status_code=201)
def add_target(data: NewTarget, ctx: Signed, app: App) -> Target:
    """Connect a system."""
    return app.targets.add(ctx, data.target, data.key)


@router.get("/usage")
def usage(ctx: Signed, app: App) -> list[TargetUsage]:
    """Requests left today, for each target."""
    return app.targets.usage(ctx)


@router.get("/{target_id}")
def get_target(target_id: str, ctx: Signed, app: App) -> Target:
    """One target."""
    return app.targets.get(ctx, target_id)


@router.put("/{target_id}")
def edit_target(target_id: str, data: TargetInput, ctx: Signed, app: App) -> Target:
    """Replace the settings. The key stays."""
    return app.targets.edit(ctx, target_id, data)


@router.put("/{target_id}/key", status_code=204)
def replace_key(target_id: str, data: Key, ctx: Signed, app: App) -> None:
    """Replace the key."""
    app.targets.replace_key(ctx, target_id, data.key)


@router.delete("/{target_id}", status_code=204)
def remove_target(target_id: str, ctx: Signed, app: App) -> None:
    """Remove a target and its key."""
    app.targets.remove(ctx, target_id)


@router.post("/{target_id}/test")
async def test_connection(target_id: str, ctx: Signed, app: App) -> ConnectionTest:
    """Send one harmless message and say what happened."""
    return await app.targets.test(ctx, target_id)


@router.post("/{target_id}/ask")
async def ask(target_id: str, data: Question, ctx: Signed, app: App) -> PlaygroundReply:
    """Ask one question. It counts towards the daily limit; nothing said is stored."""
    return await app.targets.ask(ctx, target_id, data.question)


@router.get("/{target_id}/packs")
def packs_used(target_id: str, ctx: Signed, app: App) -> list[PackUse]:
    """The sets of cases this system was run on."""
    return app.overviews.packs_of(ctx, target_id)


@router.get("/{target_id}/history")
def target_history(target_id: str, ctx: Signed, app: App) -> list[HistoryPoint]:
    """Scores over time."""
    return app.results.history(ctx, target_id=target_id)
