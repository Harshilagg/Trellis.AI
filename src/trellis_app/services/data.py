"""What a client controls about their data."""

from __future__ import annotations

from datetime import timedelta

from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import AuditEvent, Context, Deleted, Org, OrgSettings
from trellis_app.ports import ClientStore, SecretStore
from trellis_app.services.audit import Audit
from trellis_core.ports.evaluation import Clock

CONFIRM = "delete all data"


class DataService:
    """Settings, retention, deletion and the audit log."""

    def __init__(
        self, store: ClientStore, secrets: SecretStore, audit: Audit, clock: Clock
    ) -> None:
        self._store = store
        self._secrets = secrets
        self._audit = audit
        self._clock = clock

    def org(self, ctx: Context) -> Org:
        """The organisation and its settings."""
        return self._store.org(ctx.org_id)

    def change_settings(self, ctx: Context, settings: OrgSettings) -> Org:
        """Replace the settings. A shorter retention applies at once."""
        org = self.org(ctx).model_copy(update={"settings": settings})
        self._store.save_org(org)
        self._audit.record(
            ctx, "change data settings", retention_days=str(settings.retention_days),
            allow_external_models=str(settings.allow_external_models).lower(),
        )  # fmt: skip
        self._expire(org)
        return org

    def _expire(self, org: Org) -> int:
        days = org.settings.retention_days
        note = f"[removed: answers are kept for {days} days]"
        return self._store.expire_answers(org.id, self._clock.now() - timedelta(days=days), note)

    def expire_old_answers(self) -> int:
        """Apply every organisation's retention. The worker calls this regularly."""
        return sum(self._expire(org) for org in self._store.orgs())

    def delete_everything(self, ctx: Context, confirm: str) -> Deleted:
        """Delete all of the organisation's data and keys. Running work stops."""
        if confirm.strip().lower() != CONFIRM:
            raise Invalid(f"to confirm, send the words: {CONFIRM}")
        for target in self._store.targets(ctx.org_id):
            self._secrets.delete(ctx.org_id, target.id)
        gone = self._store.delete_org_data(ctx.org_id)
        counts = {k: str(v) for k, v in gone.model_dump().items()}
        self._audit.record(ctx, "delete all data", **counts)
        return gone

    def audit(self, ctx: Context, limit: int = 200) -> list[AuditEvent]:
        """Newest first."""
        return self._audit.latest(ctx, limit)
