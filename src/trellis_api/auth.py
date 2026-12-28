"""Who is asking: a session cookie from the browser, or a bearer token from a script."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request

from trellis_app.container import AppContainer
from trellis_app.domain.errors import Unauthorized
from trellis_app.domain.models import Context

COOKIE = "trellis_session"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def container(request: Request) -> AppContainer:
    """The services."""
    app = request.app.state.container
    assert isinstance(app, AppContainer)
    return app


App = Annotated[AppContainer, Depends(container)]


def secret_of(request: Request) -> str | None:
    """The bearer token, or else the cookie."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(COOKIE)


def signed_in(request: Request, app: App) -> Context:
    """The organisation and person behind a request."""
    if "authorization" not in request.headers and request.method not in SAFE_METHODS:
        same_site(request)
    return app.accounts.context(secret_of(request))


def same_site(request: Request) -> None:
    """Refuse a change that another website makes the browser send."""
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).netloc != request.headers.get("host"):
        raise Unauthorized("this request came from another website")


Signed = Annotated[Context, Depends(signed_in)]
