"""What a client controls about their data."""

from __future__ import annotations

from datetime import timedelta

from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import (
    AuditEvent,
    Context,
    Deleted,
    OutsideProvider,
    Workspace,
    WorkspaceSettings,
)
from trellis_app.ports import ClientStore, ModelBudgets, SecretStore
from trellis_app.services.audit import Audit
from trellis_app.services.runs import RunService
from trellis_core.ports.evaluation import Clock

CONFIRM = "delete all data"


class DataService:
    """Settings, retention, deletion and the audit log."""

    def __init__(
        self,
        store: ClientStore,
        secrets: SecretStore,
        budgets: ModelBudgets,
        runs: RunService,
        audit: Audit,
        clock: Clock,
    ) -> None:
        self._store = store
        self._secrets = secrets
        self._budgets = budgets
        self._runs = runs
        self._audit = audit
        self._clock = clock

    def workspace(self, ctx: Context) -> Workspace:
        """The workspace and its settings."""
        return self._store.workspace(ctx.workspace_id)

    def providers(self) -> list[OutsideProvider]:
        """Outside providers, and whether their terms let them receive client data."""
        return self._budgets.providers()

    def _check_providers(self, settings: WorkspaceSettings) -> None:
        fit = {p.name for p in self.providers() if p.can_be_allowed}
        if refused := sorted(set(settings.outside_providers) - fit):
            raise Invalid(
                f"{', '.join(refused)} can't be allowed: only providers whose terms say they don't "
                f"train on API data can ({', '.join(sorted(fit)) or 'none now'})"
            )
        if settings.allow_outside_processing and not settings.outside_providers:
            raise Invalid("name at least one provider to allow")

    def change_settings(self, ctx: Context, settings: WorkspaceSettings) -> Workspace:
        """Replace the settings. They apply at once, also to runs that are going."""
        self._check_providers(settings)
        workspace = self.workspace(ctx).model_copy(update={"settings": settings})
        self._store.save_workspace(workspace)
        self._audit.record(
            ctx, "change data settings", retention_days=str(settings.retention_days),
            outside_processing="allowed" if settings.allow_outside_processing else "off",
            outside_providers=", ".join(sorted(settings.allowed_providers)) or "none",
        )  # fmt: skip
        self._runs.stop_disallowed(ctx)
        self._expire(workspace)
        return workspace

    def _expire(self, workspace: Workspace) -> int:
        days = workspace.settings.retention_days
        note = f"[removed: answers are kept for {days} days]"
        return self._store.expire_answers(
            workspace.id, self._clock.now() - timedelta(days=days), note
        )

    def expire_old_answers(self) -> int:
        """Apply every workspace's retention. The worker calls this regularly."""
        return sum(self._expire(workspace) for workspace in self._store.workspaces())

    def delete_everything(self, ctx: Context, confirm: str) -> Deleted:
        """Delete all of the workspace's data and keys. Running work stops."""
        if confirm.strip().lower() != CONFIRM:
            raise Invalid(f"to confirm, send the words: {CONFIRM}")
        for target in self._store.targets(ctx.workspace_id):
            self._secrets.delete(ctx.workspace_id, target.id)
        gone = self._store.delete_workspace_data(ctx.workspace_id)
        counts = {k: str(v) for k, v in gone.model_dump().items()}
        self._audit.record(ctx, "delete all data", **counts)
        return gone

    def audit(self, ctx: Context, limit: int = 200) -> list[AuditEvent]:
        """Newest first."""
        return self._audit.latest(ctx, limit)
