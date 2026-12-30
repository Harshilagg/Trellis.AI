"""Connect a client's AI system."""

from __future__ import annotations

from urllib.parse import urlsplit

from trellis_app.domain.errors import Conflict, Invalid
from trellis_app.domain.models import (
    OPEN_STATES,
    ConnectionTest,
    Context,
    PlaygroundReply,
    Target,
    TargetInput,
    TargetUsage,
    new_id,
)
from trellis_app.domain.replies import the_answer_place
from trellis_app.ports import ClientStore, Prober, SecretStore
from trellis_app.services.audit import Audit
from trellis_core.ports.evaluation import Clock

NOT_READY = "{} isn't ready: test the connection and choose where the answer is"


class TargetService:
    """Add, edit, test and remove targets. Keys go in, and never come out."""

    def __init__(
        self,
        store: ClientStore,
        secrets: SecretStore,
        prober: Prober,
        audit: Audit,
        clock: Clock,
        provider_hosts: frozenset[str] = frozenset(),
    ) -> None:
        """provider_hosts: services Trellis itself uses; there only its free models may be asked."""
        self._provider_hosts = provider_hosts
        self._store = store
        self._secrets = secrets
        self._prober = prober
        self._audit = audit
        self._clock = clock

    def all(self, ctx: Context) -> list[Target]:
        """All targets."""
        return self._store.targets(ctx.workspace_id)

    def get(self, ctx: Context, target_id: str) -> Target:
        """One target."""
        return self._store.target(ctx.workspace_id, target_id)

    def usage(self, ctx: Context) -> list[TargetUsage]:
        """Requests left today, for each target."""
        return [
            TargetUsage(
                target_id=t.id, name=t.name, limit=t.daily_request_cap, left=self._left(ctx, t)
            )
            for t in self.all(ctx)
        ]  # fmt: skip

    def add(self, ctx: Context, data: TargetInput, key: str | None = None) -> Target:
        """Save a new target, and its key if it has one."""
        self._check_host(data)
        now = self._clock.now()
        key = self._clean_key(key) if key else None
        target = Target(
            **data.model_dump(), id=new_id("tgt"), workspace_id=ctx.workspace_id,
            user_id=ctx.user_id, has_key=bool(key), created_at=now, updated_at=now,
        )  # fmt: skip
        self._store.save_target(target)
        if key:
            try:
                self._secrets.put(ctx.workspace_id, target.id, key)
            except Exception:
                self._store.delete_target(ctx.workspace_id, target.id)  # don't claim a key we lack
                raise
        self._audit.record(ctx, "add target", target=target.name, target_id=target.id)
        return target

    def edit(self, ctx: Context, target_id: str, data: TargetInput) -> Target:
        """Replace the settings; the key stays."""
        self._check_host(data)
        old = self.get(ctx, target_id)
        self._not_in_use(ctx, target_id)
        target = Target(
            **data.model_dump(), id=old.id, workspace_id=old.workspace_id, user_id=old.user_id,
            has_key=old.has_key, created_at=old.created_at, updated_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_target(target)
        self._audit.record(ctx, "edit target", target=target.name, target_id=target.id)
        return target

    def replace_key(self, ctx: Context, target_id: str, key: str) -> None:
        """Save a new key over the old one."""
        target = self.get(ctx, target_id)
        self._secrets.put(ctx.workspace_id, target.id, self._clean_key(key))
        self._store.save_target(
            target.model_copy(update={"has_key": True, "updated_at": self._clock.now()})
        )
        self._audit.record(ctx, "change key", target=target.name, target_id=target.id)

    def remove(self, ctx: Context, target_id: str) -> None:
        """Forget a target and its key. Finished runs keep their results."""
        target = self.get(ctx, target_id)
        self._not_in_use(ctx, target_id)
        self._secrets.delete(ctx.workspace_id, target.id)
        self._store.delete_target(ctx.workspace_id, target.id)
        self._audit.record(ctx, "remove target", target=target.name, target_id=target.id)

    async def test(self, ctx: Context, target_id: str) -> ConnectionTest:
        """Send one harmless message. It counts towards the daily cap.

        If the user hasn't said where the answer is and only one place fits, save that place.
        """
        target = self._one_request(ctx, target_id)
        result = await self._prober.probe(target, self._secrets.get(ctx.workspace_id, target.id))
        place = None if target.is_ready else the_answer_place(result.answer_places)
        if place is not None:
            text = next(p.text for p in result.answer_places if p.path == place)
            result = result.model_copy(
                update={
                    "ok": True, "reason": "connected, and the answer was found by itself",
                    "answer": text, "answer_places": [], "answer_path_saved": place,
                }
            )  # fmt: skip
            self._store.save_target(
                target.model_copy(update={"answer_path": place, "updated_at": self._clock.now()})
            )
        self._audit.record(
            ctx, "test connection", target=target.name, target_id=target.id,
            ok=str(result.ok).lower(),
        )  # fmt: skip
        return result

    async def ask(self, ctx: Context, target_id: str, question: str) -> PlaygroundReply:
        """Ask one question. It counts towards the daily cap, and nothing said is stored."""
        if not question.strip():
            raise Invalid("write a question first")
        target = self.get(ctx, target_id)
        if not target.is_ready:
            raise Invalid(NOT_READY.format(target.name))
        target = self._one_request(ctx, target_id)
        said = await self._prober.ask(
            target, self._secrets.get(ctx.workspace_id, target.id), question.strip()
        )
        self._audit.record(
            ctx, "ask in playground", target=target.name, target_id=target.id,
            ok=str(said.ok).lower(),
        )  # fmt: skip
        return PlaygroundReply(**said.model_dump(), left_today=self._left(ctx, target))

    def _one_request(self, ctx: Context, target_id: str) -> Target:
        """The target, with one request taken from its daily limit."""
        target = self.get(ctx, target_id)
        now = self._clock.now()
        free_at = self._store.count_request(
            ctx.workspace_id, target.id, now, target.daily_request_cap
        )
        if free_at is not None:
            raise Conflict(f"today's limit of {target.daily_request_cap} requests is used up")
        return target

    def _left(self, ctx: Context, target: Target) -> int:
        used = self._store.requests_today(ctx.workspace_id, target.id, self._clock.now())
        return max(0, target.daily_request_cap - used)

    def _check_host(self, data: TargetInput) -> None:
        addresses = [data.url, *([data.reset_address] if data.reset_address else [])]
        if any(urlsplit(a).hostname in self._provider_hosts for a in addresses):
            raise Invalid(
                "this provider is used here on free models only: choose one of the listed "
                "models for the run instead of adding a target"
            )

    def _clean_key(self, key: str) -> str:
        key = key.strip()
        if not key or not key.isascii() or any(c in key for c in "\r\n"):
            raise Invalid("this is not a usable key: it is empty, or has unusual characters")
        return key

    def _not_in_use(self, ctx: Context, target_id: str) -> None:
        for run in self._store.runs(ctx.workspace_id):
            if (
                run.spec.target_id == target_id
                and self._store.job(ctx.workspace_id, run.id).state in OPEN_STATES
            ):
                raise Conflict("a run is using this target; cancel it or wait until it is done")
