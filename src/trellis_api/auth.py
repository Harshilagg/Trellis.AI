"""Who may ask, and who is asking. One middleware decides both, for every address of the API.

There is no sign-in yet: whoever reaches the API is the default user. So what keeps others out is
the address it listens on, the check on the Host header, the check on other websites, and a
password as soon as another computer can reach it. A sign-in would replace `_who`.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import ipaddress
from collections.abc import Awaitable, Callable
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from trellis_app.container import AppContainer
from trellis_app.domain.errors import Unauthorized
from trellis_app.domain.models import Context
from trellis_core.domain.errors import ConfigError

HOST = "127.0.0.1"
LOCAL_NAMES = ("127.0.0.1", "localhost")
PASSWORD = "TRELLIS_ACCESS_PASSWORD"
MIN_PASSWORD = 12
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def is_this_computer(host: str) -> bool:
    """Whether only programs on this computer can reach this address."""
    host = host.strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_address(host: str, password: str | None) -> None:
    """Refuse to listen where others can reach it without a password."""
    if password is not None and len(password) < MIN_PASSWORD:
        raise ConfigError(f"{PASSWORD} needs at least {MIN_PASSWORD} characters")
    if password is None and not is_this_computer(host):
        raise ConfigError(
            f"{host or 'this address'} can be reached from other computers. Set {PASSWORD} first, "
            f"or use {HOST}"
        )


def container(request: Request) -> AppContainer:
    """The services."""
    app = request.app.state.container
    assert isinstance(app, AppContainer)
    return app


def _basic_password(header: str) -> str:
    """The password a browser sends after its own prompt. The name is ignored."""
    try:
        text = base64.b64decode(header[6:].strip(), validate=True).decode()
    except (binascii.Error, UnicodeDecodeError):
        return ""
    return text.partition(":")[2]


def _who(request: Request, password: str | None) -> Context:
    """The user behind a request, or Unauthorized."""
    accounts = container(request).accounts
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return accounts.by_token(header[7:].strip())
    if password is not None:
        given = _basic_password(header) if header.lower().startswith("basic ") else ""
        if not hmac.compare_digest(given.encode(), password.encode()):
            raise Unauthorized("this needs the access password, or an API token")
    # a browser adds the password by itself, so this counts with a password too
    origin = request.headers.get("origin")
    if (
        request.method not in SAFE_METHODS
        and origin is not None
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        raise Unauthorized("this request came from another website")
    return accounts.default()


def add_access(app: FastAPI, password: str | None) -> None:
    """Nothing is answered, not even the API's description, before this has agreed."""

    @app.middleware("http")
    async def access(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            request.state.context = await run_in_threadpool(_who, request, password)
        except Unauthorized as exc:
            headers = {"WWW-Authenticate": 'Basic realm="Access password", charset="UTF-8"'}
            return JSONResponse(
                {"error": {"message": str(exc)}}, 401, headers if password is not None else None
            )
        return await call_next(request)


def asking(request: Request) -> Context:
    """The workspace and person behind a request."""
    context = request.state.context
    assert isinstance(context, Context)
    return context


App = Annotated[AppContainer, Depends(container)]
Signed = Annotated[Context, Depends(asking)]
