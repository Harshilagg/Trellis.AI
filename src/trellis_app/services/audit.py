"""The audit log."""

from __future__ import annotations

from trellis_app.domain.models import AuditEvent, Context
from trellis_app.ports import ClientStore
from trellis_core.ports.evaluation import Clock


class Audit:
    """Records what people and scripts did. Never keys, questions or answers."""

    def __init__(self, store: ClientStore, clock: Clock) -> None:
        self._store = store
        self._clock = clock

    def record(self, ctx: Context, action: str, **detail: str) -> None:
        """Add one event."""
        self._store.add_audit(
            AuditEvent(
                workspace_id=ctx.workspace_id, user_id=ctx.user_id, at=self._clock.now(),
                actor=ctx.actor, action=action, detail=detail,
            )
        )  # fmt: skip

    def latest(self, ctx: Context, limit: int = 200) -> list[AuditEvent]:
        """Newest first."""
        return self._store.audit(ctx.workspace_id, limit)
