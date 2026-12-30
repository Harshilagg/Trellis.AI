"""What the services need from outside. Adapters implement these."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from trellis_app.domain.client_cases import StoredClientCase
from trellis_app.domain.models import (
    Asked,
    AuditEvent,
    CatalogueRow,
    ClientPack,
    ConnectionTest,
    Deleted,
    Job,
    JobState,
    ModelInfo,
    OutsideProvider,
    PackVersion,
    Report,
    Run,
    Target,
    Token,
    TrellisChoice,
    User,
    Workspace,
)
from trellis_core.domain.cases import TestCase, TestPack
from trellis_core.domain.reports import RunManifest
from trellis_core.domain.results import CaseResult


class WorkerStore(Protocol):
    """All a worker needs: a claimed job, its frozen cases, and somewhere to put results.

    A self-hosted worker (planned) will implement this over the API and send back only scores,
    so keep it small and never add client-wide reads here.
    """

    def claim_job(self, worker: str, now: datetime, stale_before: datetime) -> Job | None:
        """Take the next job that may run, or one whose worker disappeared."""
        ...

    def heartbeat(self, worker: str, job: Job | None, now: datetime) -> bool:
        """Say the worker is alive. False: the job was cancelled, deleted or taken over."""
        ...

    def update_job(self, worker: str, job: Job) -> bool:
        """Save progress or the final state. False if this worker no longer holds the job."""
        ...

    def run(self, workspace_id: str, run_id: str) -> Run:
        """The run."""
        ...

    def run_cases(self, workspace_id: str, run_id: str) -> TestPack:
        """The frozen cases of the run."""
        ...

    def target(self, workspace_id: str, target_id: str) -> Target:
        """The target."""
        ...

    def allowed_providers(self, workspace_id: str) -> frozenset[str]:
        """The outside providers that may see this workspace's data now."""
        ...

    def save_manifest(self, workspace_id: str, manifest: RunManifest) -> None:
        """Remember how the run was started."""
        ...

    def manifest(self, workspace_id: str, run_id: str) -> RunManifest | None:
        """What was remembered, if the run has started."""
        ...

    def save_result(self, workspace_id: str, run_id: str, result: CaseResult) -> None:
        """Save one answer. A second result for the same case and repeat replaces the first."""
        ...

    def results(self, workspace_id: str, run_id: str) -> list[CaseResult]:
        """Every answer so far."""
        ...

    def count_request(
        self, workspace_id: str, target_id: str, now: datetime, cap: int
    ) -> datetime | None:
        """Count one request to a target. If the daily cap is used up: when one is free again."""
        ...


class ClientStore(WorkerStore, Protocol):
    """Everything a client owns. Every method is limited to one workspace."""

    def save_workspace(self, workspace: Workspace) -> None:
        """Create or replace."""
        ...

    def workspace(self, workspace_id: str) -> Workspace:
        """Read, or raise NotFound."""
        ...

    def workspaces(self) -> list[Workspace]:
        """Every workspace (for housekeeping)."""
        ...

    def first_start(self, workspace: Workspace, user: User) -> None:
        """Create them, unless there is a user already."""
        ...

    def users(self) -> list[User]:
        """Everyone, the first one first."""
        ...

    def save_token(self, token: Token, token_hash: str) -> None:
        """Remember a token by its hash."""
        ...

    def token(self, token_hash: str, now: datetime) -> Token | None:
        """The token, unless it is unknown or has expired."""
        ...

    def tokens(self, workspace_id: str) -> list[Token]:
        """The workspace's API tokens."""
        ...

    def delete_token(self, workspace_id: str, token_id: str) -> bool:
        """Revoke a token."""
        ...

    def save_target(self, target: Target) -> None:
        """Create or replace."""
        ...

    def targets(self, workspace_id: str) -> list[Target]:
        """All targets, by name."""
        ...

    def delete_target(self, workspace_id: str, target_id: str) -> None:
        """Remove."""
        ...

    def requests_today(self, workspace_id: str, target_id: str, now: datetime) -> int:
        """Requests to a target in the last 24 hours."""
        ...

    def save_pack(self, pack: ClientPack) -> None:
        """Create."""
        ...

    def save_checks(self, pack: ClientPack) -> None:
        """Replace the ready-made checks of a pack that exists, or raise NotFound."""
        ...

    def packs(self, workspace_id: str) -> list[ClientPack]:
        """All packs, by name."""
        ...

    def pack(self, workspace_id: str, pack_id: str) -> ClientPack:
        """Read, or raise NotFound."""
        ...

    def delete_pack(self, workspace_id: str, pack_id: str) -> None:
        """Remove a pack, its cases and versions."""
        ...

    def save_cases(
        self, workspace_id: str, pack_id: str, cases: Sequence[StoredClientCase]
    ) -> None:
        """Create or replace by case id, keeping the order of the pack."""
        ...

    def cases(self, workspace_id: str, pack_id: str) -> list[StoredClientCase]:
        """The cases of a pack, in order."""
        ...

    def save_version(self, version: PackVersion, cases: Sequence[TestCase]) -> None:
        """Store a new version."""
        ...

    def versions(self, workspace_id: str, pack_id: str) -> list[PackVersion]:
        """Oldest first."""
        ...

    def version_cases(self, workspace_id: str, pack_id: str, version: int) -> list[TestCase]:
        """The cases of a version, or raise NotFound."""
        ...

    def save_run(self, run: Run, cases: TestPack, job: Job) -> None:
        """Store a new run and queue its job, together."""
        ...

    def runs(self, workspace_id: str) -> list[Run]:
        """Newest first."""
        ...

    def job(self, workspace_id: str, run_id: str) -> Job:
        """The job of a run."""
        ...

    def change_state(
        self, workspace_id: str, run_id: str, allowed: set[JobState], job: Job
    ) -> bool:
        """Replace the job if it is in an allowed state, and take it from its worker."""
        ...

    def worker_seen(self) -> datetime | None:
        """When a worker last said it was alive."""
        ...

    def save_report(self, report: Report, content: str) -> None:
        """Keep an exported report."""
        ...

    def reports(self, workspace_id: str) -> list[Report]:
        """Newest first."""
        ...

    def report(self, workspace_id: str, report_id: str) -> tuple[Report, str]:
        """A report and its content."""
        ...

    def add_audit(self, event: AuditEvent) -> None:
        """Record an action."""
        ...

    def audit(self, workspace_id: str, limit: int) -> list[AuditEvent]:
        """Newest first."""
        ...

    def expire_answers(self, workspace_id: str, before: datetime, note: str) -> int:
        """Remove answers, traces, reasons and reports older than this; keep verdicts."""
        ...

    def delete_workspace_data(self, workspace_id: str) -> Deleted:
        """Remove everything but the account and settings, and overwrite it on disk."""
        ...


class SecretStore(Protocol):
    """Keeps target keys outside the database."""

    def put(self, workspace_id: str, target_id: str, key: str) -> None:
        """Save or replace."""
        ...

    def get(self, workspace_id: str, target_id: str) -> str | None:
        """Read, or None."""
        ...

    def delete(self, workspace_id: str, target_id: str) -> None:
        """Remove, if it is there."""
        ...


class Prober(Protocol):
    """Tries a connection."""

    async def probe(self, target: Target, key: str | None) -> ConnectionTest:
        """Send one harmless message."""
        ...

    async def ask(self, target: Target, key: str | None, question: str) -> Asked:
        """Send one question from the playground."""
        ...


class CaseLibrary(Protocol):
    """Trellis' own cases, read only."""

    def catalogue(self) -> list[CatalogueRow]:
        """The tasks a user can run cases of."""
        ...

    def choose(self, choices: Sequence[TrellisChoice]) -> list[TestCase]:
        """The runnable cases behind these choices."""
        ...


class ModelBudgets(Protocol):
    """The free models Trellis may call."""

    def models(self) -> list[ModelInfo]:
        """Models that can be chosen for a run."""
        ...

    def judge(self, client_data: bool) -> ModelInfo | None:
        """The judge: another one for runs that hold client data."""
        ...

    def providers(self) -> list[OutsideProvider]:
        """Every provider behind these models, and whether its terms allow client data."""
        ...
