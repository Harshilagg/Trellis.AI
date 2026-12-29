"""Data controls."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from trellis_api.auth import App, Signed
from trellis_app.domain.models import (
    AuditEvent,
    Deleted,
    OutsideProvider,
    Overview,
    WorkspaceSettings,
)
from trellis_core.domain.cases import Frozen

router = APIRouter(tags=["data"])


class Confirm(Frozen):
    """Send exactly: delete all data."""

    confirm: str


@router.get("/overview")
def overview(ctx: Signed, app: App) -> Overview:
    """Every system with its latest score, and the latest runs."""
    return app.overviews.overview(ctx)


@router.get("/settings")
def settings(ctx: Signed, app: App) -> WorkspaceSettings:
    """How long answers are kept, and which outside providers may see your data."""
    return app.data.workspace(ctx).settings


@router.get("/outside-providers")
def outside_providers(_: Signed, app: App) -> list[OutsideProvider]:
    """Companies whose models Trellis can call, and whether they can be allowed to see your data."""
    return app.data.providers()


@router.put("/settings")
def change_settings(data: WorkspaceSettings, ctx: Signed, app: App) -> WorkspaceSettings:
    """Change the data settings. They apply at once, also to runs that are going."""
    return app.data.change_settings(ctx, data).settings


@router.get("/audit")
def audit(
    ctx: Signed,
    app: App,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    target: str | None = None,
) -> list[AuditEvent]:
    """Who did what, newest first. target: only what concerns one system."""
    if target is not None:
        return app.overviews.activity(ctx, target, limit)
    return app.data.audit(ctx, limit)


@router.post("/delete-all-data")
def delete_all(data: Confirm, ctx: Signed, app: App) -> Deleted:
    """Delete every target, key, pack, run, answer and report. This can't be undone."""
    return app.data.delete_everything(ctx, data.confirm)
