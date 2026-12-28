"""Sign-in and API tokens."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import Field

from trellis_api.auth import COOKIE, App, Signed, same_site, secret_of
from trellis_app.domain.models import Name, Token
from trellis_app.services.accounts import SESSION_LASTS
from trellis_core.domain.cases import Frozen

router = APIRouter(tags=["account"])


class SetUp(Frozen):
    """The first account."""

    organisation: Name
    name: Name
    password: str = Field(max_length=200)


class SignIn(Frozen):
    """Name and password."""

    name: str
    password: str = Field(max_length=200)


class NewToken(Frozen):
    """What the token is for."""

    name: Name


class CreatedToken(Frozen):
    """A new token. `secret` is shown only this once."""

    token: Token
    secret: str


class Who(Frozen):
    """The signed-in person."""

    organisation: str
    name: str


class Status(Frozen):
    """What a client needs to know before signing in."""

    set_up: bool
    worker_running: bool


def _remember(response: Response, secret: str) -> None:
    response.set_cookie(
        COOKIE, secret, max_age=int(SESSION_LASTS.total_seconds()), httponly=True,
        samesite="strict",
    )  # fmt: skip


@router.get("/status")
def status(app: App) -> Status:
    """Whether an account exists, and whether a worker is running."""
    return Status(set_up=app.accounts.is_set_up, worker_running=app.runs.worker_alive())


@router.post("/setup", status_code=201)
def set_up(data: SetUp, app: App, request: Request, response: Response) -> Who:
    """Create the owner account. Works once."""
    same_site(request)
    _remember(response, app.accounts.set_up(data.organisation, data.name, data.password))
    return Who(organisation=data.organisation, name=data.name)


@router.post("/session", status_code=201)
def sign_in(data: SignIn, app: App, request: Request, response: Response) -> Who:
    """Sign in; sets a cookie."""
    same_site(request)
    secret = app.accounts.sign_in(data.name, data.password)
    _remember(response, secret)
    ctx = app.accounts.context(secret)
    return Who(organisation=app.data.org(ctx).name, name=ctx.actor)


@router.delete("/session", status_code=204)
def sign_out(_: Signed, app: App, request: Request, response: Response) -> None:
    """Sign out."""
    app.accounts.sign_out(secret_of(request) or "")
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(ctx: Signed, app: App) -> Who:
    """Who is signed in."""
    return Who(organisation=app.data.org(ctx).name, name=ctx.actor)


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
