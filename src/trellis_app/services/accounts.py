"""Sign-in: one owner account for now, but every request carries its organisation."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import timedelta

from trellis_app.domain.errors import Conflict, Invalid, NotFound, Unauthorized
from trellis_app.domain.models import Context, Org, Token, User, new_id
from trellis_app.ports import ClientStore
from trellis_app.services.audit import Audit
from trellis_core.ports.evaluation import Clock

MIN_PASSWORD = 10
SESSION_LASTS = timedelta(hours=12)
API_TOKEN_PREFIX = "trl_"


def hash_password(password: str) -> str:
    """Salted scrypt."""
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def password_matches(password: str, stored: str) -> bool:
    """Compare in constant time."""
    salt, _, digest = stored.partition("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


def token_hash(token: str) -> str:
    """Tokens are long and random, so one plain hash is enough."""
    return hashlib.sha256(token.encode()).hexdigest()


class AccountService:
    """Set up, sign in and out, and manage API tokens."""

    def __init__(self, store: ClientStore, audit: Audit, clock: Clock) -> None:
        self._store = store
        self._audit = audit
        self._clock = clock

    @property
    def is_set_up(self) -> bool:
        """Whether the owner account exists."""
        return bool(self._store.users())

    def set_up(self, org_name: str, user_name: str, password: str) -> str:
        """Create the organisation and its owner, once. Returns a session token."""
        if self.is_set_up:
            raise Conflict("the owner account already exists; sign in instead")
        self._check(password)
        org = Org(id=new_id("org"), name=org_name, created_at=self._clock.now())
        user = User(
            id=new_id("user"), org_id=org.id, name=user_name, password_hash=hash_password(password)
        )
        self._store.save_org(org)
        self._store.save_user(user)
        self._audit.record(Context(org_id=org.id, actor=user.name), "create account")
        return self._session(user)

    def _check(self, password: str) -> None:
        if len(password) < MIN_PASSWORD:
            raise Invalid(f"use a password of at least {MIN_PASSWORD} characters")

    def sign_in(self, user_name: str, password: str) -> str:
        """Return a session token."""
        user = next((u for u in self._store.users() if u.name == user_name), None)
        # hash anyway, so the time taken doesn't tell whether the name exists
        stored = user.password_hash if user else hash_password("")
        if not password_matches(password, stored) or user is None:
            raise Unauthorized("wrong name or password")
        self._audit.record(Context(org_id=user.org_id, actor=user.name), "sign in")
        return self._session(user)

    def _session(self, user: User) -> str:
        secret = secrets.token_urlsafe(32)
        now = self._clock.now()
        token = Token(
            id=new_id("ses"), org_id=user.org_id, kind="session", name=user.name, created_at=now,
            expires_at=now + SESSION_LASTS,
        )  # fmt: skip
        self._store.save_token(token, token_hash(secret))
        return secret

    def context(self, secret: str | None) -> Context:
        """Who a session or API token belongs to."""
        token = self._store.token(token_hash(secret), self._clock.now()) if secret else None
        if token is None:
            raise Unauthorized("sign in first, or send a valid API token")
        actor = token.name if token.kind == "session" else f"API token {token.name}"
        return Context(org_id=token.org_id, actor=actor)

    def sign_out(self, secret: str) -> None:
        """End this session."""
        token = self._store.token(token_hash(secret), self._clock.now())
        if token is not None and token.kind == "session":
            self._store.delete_token(token.org_id, token.id)

    def reset_password(self, password: str) -> str:
        """For someone at this computer (command line only). Signs everyone out."""
        self._check(password)
        users = self._store.users()
        if not users:
            raise Conflict("there is no account yet; create it in the app")
        user = users[0].model_copy(update={"password_hash": hash_password(password)})
        self._store.save_user(user)
        self._store.delete_sessions()
        self._audit.record(Context(org_id=user.org_id, actor="command line"), "reset password")
        return user.name

    def create_token(self, ctx: Context, name: str) -> tuple[Token, str]:
        """A new API token. Its secret is shown only now."""
        secret = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
        token = Token(
            id=new_id("tok"), org_id=ctx.org_id, kind="api", name=name,
            created_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_token(token, token_hash(secret))
        self._audit.record(ctx, "create API token", name=name)
        return token, secret

    def tokens(self, ctx: Context) -> list[Token]:
        """The API tokens, without their secrets."""
        return self._store.tokens(ctx.org_id)

    def revoke_token(self, ctx: Context, token_id: str) -> None:
        """Make a token useless at once."""
        if not self._store.delete_token(ctx.org_id, token_id):
            raise NotFound("no such token")
        self._audit.record(ctx, "revoke API token", token=token_id)
