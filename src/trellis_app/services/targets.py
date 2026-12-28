"""Connect a client's AI system."""

from __future__ import annotations

from urllib.parse import urlsplit

from trellis_app.domain.errors import Conflict, Invalid
from trellis_app.domain.models import (
    OPEN_STATES,
    ConnectionTest,
    Context,
    Target,
    TargetInput,
    new_id,
)
from trellis_app.ports import ClientStore, Prober, SecretStore
from trellis_app.services.audit import Audit
from trellis_core.ports.evaluation import Clock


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
        return self._store.targets(ctx.org_id)

    def get(self, ctx: Context, target_id: str) -> Target:
        """One target."""
        return self._store.target(ctx.org_id, target_id)

    def add(self, ctx: Context, data: TargetInput, key: str | None = None) -> Target:
        """Save a new target, and its key if it has one."""
        self._check_host(data)
        now = self._clock.now()
        key = self._clean_key(key) if key else None
        target = Target(
            **data.model_dump(), id=new_id("tgt"), org_id=ctx.org_id, has_key=bool(key),
            created_at=now, updated_at=now,
        )  # fmt: skip
        self._store.save_target(target)
        if key:
            try:
                self._secrets.put(ctx.org_id, target.id, key)
            except Exception:
                self._store.delete_target(ctx.org_id, target.id)  # don't claim a key we lack
                raise
        self._audit.record(ctx, "add target", target=target.name)
        return target

    def edit(self, ctx: Context, target_id: str, data: TargetInput) -> Target:
        """Replace the settings; the key stays."""
        self._check_host(data)
        old = self.get(ctx, target_id)
        self._not_in_use(ctx, target_id)
        target = Target(
            **data.model_dump(), id=old.id, org_id=old.org_id, has_key=old.has_key,
            created_at=old.created_at, updated_at=self._clock.now(),
        )  # fmt: skip
        self._store.save_target(target)
        self._audit.record(ctx, "edit target", target=target.name)
        return target

    def replace_key(self, ctx: Context, target_id: str, key: str) -> None:
        """Save a new key over the old one."""
        target = self.get(ctx, target_id)
        self._secrets.put(ctx.org_id, target.id, self._clean_key(key))
        self._store.save_target(
            target.model_copy(update={"has_key": True, "updated_at": self._clock.now()})
        )
        self._audit.record(ctx, "change key", target=target.name)

    def remove(self, ctx: Context, target_id: str) -> None:
        """Forget a target and its key. Finished runs keep their results."""
        target = self.get(ctx, target_id)
        self._not_in_use(ctx, target_id)
        self._secrets.delete(ctx.org_id, target.id)
        self._store.delete_target(ctx.org_id, target.id)
        self._audit.record(ctx, "remove target", target=target.name)

    async def test(self, ctx: Context, target_id: str) -> ConnectionTest:
        """Send one harmless message. It counts towards the daily cap."""
        target = self.get(ctx, target_id)
        now = self._clock.now()
        free_at = self._store.count_request(ctx.org_id, target.id, now, target.daily_request_cap)
        if free_at is not None:
            raise Conflict(f"today's limit of {target.daily_request_cap} requests is used up")
        result = await self._prober.probe(target, self._secrets.get(ctx.org_id, target.id))
        self._audit.record(ctx, "test connection", target=target.name, ok=str(result.ok).lower())
        return result

    def _check_host(self, data: TargetInput) -> None:
        if urlsplit(data.url).hostname in self._provider_hosts:
            raise Invalid(
                "Trellis uses this provider itself, on free models only: choose one of the listed "
                "models for the run instead of adding a target"
            )

    def _clean_key(self, key: str) -> str:
        key = key.strip()
        if not key or not key.isascii() or any(c in key for c in "\r\n"):
            raise Invalid("this is not a usable key: it is empty, or has unusual characters")
        return key

    def _not_in_use(self, ctx: Context, target_id: str) -> None:
        for run in self._store.runs(ctx.org_id):
            if (
                run.spec.target_id == target_id
                and self._store.job(ctx.org_id, run.id).state in OPEN_STATES
            ):
                raise Conflict("a run is using this target; cancel it or wait until it is done")
