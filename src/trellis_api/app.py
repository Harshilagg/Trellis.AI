"""Builds the FastAPI app."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from trellis_api.auth import LOCAL_NAMES, add_access
from trellis_api.routes import account, data, packs, runs, targets
from trellis_app.container import AppContainer
from trellis_app.domain.errors import Conflict, Invalid, NotFound, Unauthorized, Unavailable
from trellis_core.domain.errors import TrellisError

logger = logging.getLogger(__name__)

PREFIX = "/api/v1"
STATUS: dict[type[TrellisError], int] = {
    Invalid: 422, NotFound: 404, Conflict: 409, Unauthorized: 401, Unavailable: 503,
}  # fmt: skip


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message}}, status_code=status)


def create_app(container: AppContainer, password: str | None = None) -> FastAPI:
    """The API over these services. password: asked for on every request."""
    app = FastAPI(
        title="AI evaluation",
        version="1",
        description="Connect an AI system, bring test cases, run evals and read the results.",
    )
    app.state.container = container
    add_access(app, password)
    # Another website can point its own name at this computer and then read answers as if they were
    # its own (DNS rebinding). With a password that gains it nothing, and any name may be right.
    names = list(LOCAL_NAMES) if password is None else ["*"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=names)

    @app.exception_handler(TrellisError)
    async def known(_: Request, exc: TrellisError) -> JSONResponse:
        status = next((code for kind, code in STATUS.items() if isinstance(exc, kind)), 500)
        return _error(status, str(exc))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # never echo the input: it can hold a key
        found = []
        for e in exc.errors()[:10]:
            where = ".".join(str(p) for p in e["loc"] if p != "body")
            what = str(e["msg"]).removeprefix("Value error, ")
            found.append(f"{where}: {what}" if where else what)
        return _error(422, "; ".join(found))

    for module in (account, targets, packs, runs, data):
        app.include_router(module.router, prefix=PREFIX)
    return app
