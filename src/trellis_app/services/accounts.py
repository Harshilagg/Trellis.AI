"""Who is asking. There is no sign-in yet: everyone is the default user of the default workspace."""

from __future__ import annotations

import hashlib
import secrets

from trellis_app.domain.errors import NotFound, Unauthorized
from trellis_app.domain.models import Context, Token, User, Workspace, new_id
from trellis_app.ports import ClientStore
from trellis_app.services.audit import Audit
from trellis_core.ports.evaluation import Clock

API_TOKEN_PREFIX = "trl_"


def token_hash(token: str) -> str:
    """Tokens are long and random, so one plain hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()


class AccountService:
    """The default user, and API tokens. A sign-in would replace `default`."""

    def __init__(self, store: ClientStore, audit: Audit, clock: Clock) -> None:
        self._store = store
        self._audit = audit
        self._clock = clock

    def default(self) -> Context:
        """The first user. Created on first start, with a workspace."""
        users = self._store.users()
        if not users:
            workspace = Workspace(
                id=new_id("ws"), name="My workspace", created_at=self._clock.now()
            )
            self._store.first_start(
                workspace, User(id=new_id("user"), workspace_id=workspace.id, name="You")
            )
            users = self._store.users()
        user = users[0]
        return Context(workspace_id=user.workspace_id, user_id=user.id, actor=user.name)

    def by_token(self, secret: str) -> Context:
        """The user an API token acts for."""
        token = self._store.token(token_hash(secret), self._clock.now())
        if token is None:
            raise Unauthorized("this API token isn't valid")
        return Context(
            workspace_id=token.workspace_id, user_id=token.user_id,
            actor=f"API token {token.name}",
        )  # fmt: skip

    def create_token(self, ctx: Context, name: str) -> tuple[Token, str]:
        """A new API token. Its secret is shown only now."""
        secret = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
        token = Token(
            id=new_id("tok"), workspace_id=ctx.workspace_id, user_id=ctx.user_id, name=name,
            created_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_token(token, token_hash(secret))
        self._audit.record(ctx, "create API token", name=name)
        return token, secret

    def tokens(self, ctx: Context) -> list[Token]:
        """The API tokens, without their secrets."""
        return self._store.tokens(ctx.workspace_id)

    def revoke_token(self, ctx: Context, token_id: str) -> None:
        """Make a token useless at once."""
        if not self._store.delete_token(ctx.workspace_id, token_id):
            raise NotFound("no such token")
        self._audit.record(ctx, "revoke API token", token=token_id)
