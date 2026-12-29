"""Who is asking, and API tokens."""

from __future__ import annotations

from fastapi import APIRouter

from trellis_api.auth import App, Signed
from trellis_app.domain.models import Name, Products, Token
from trellis_core.domain.cases import Frozen

router = APIRouter(tags=["account"])


class NewToken(Frozen):
    """What the token is for."""

    name: Name


class CreatedToken(Frozen):
    """A new token. `secret` is shown only this once."""

    token: Token
    secret: str


class Who(Frozen):
    """The person asking, and their workspace."""

    workspace: str
    name: str
    products: Products


class Status(Frozen):
    """Whether everything that is needed is running."""

    worker_running: bool


@router.get("/status")
def status(_: Signed, app: App) -> Status:
    """Whether a worker is running."""
    return Status(worker_running=app.runs.worker_alive())


@router.get("/me")
def me(ctx: Signed, app: App) -> Who:
    """Who is asking, and which products the workspace has switched on."""
    workspace = app.data.workspace(ctx)
    return Who(workspace=workspace.name, name=ctx.actor, products=workspace.products)


@router.get("/tokens")
def tokens(ctx: Signed, app: App) -> list[Token]:
    """API tokens, without their secrets."""
    return app.accounts.tokens(ctx)


@router.post("/tokens", status_code=201)
def create_token(data: NewToken, ctx: Signed, app: App) -> CreatedToken:
    """Create an API token for a script or CI."""
    token, secret = app.accounts.create_token(ctx, data.name)
    return CreatedToken(token=token, secret=secret)


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(token_id: str, ctx: Signed, app: App) -> None:
    """Revoke a token."""
    app.accounts.revoke_token(ctx, token_id)
