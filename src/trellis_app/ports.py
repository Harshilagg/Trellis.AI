"""What the services need from outside. Adapters implement these."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from trellis_app.domain.client_cases import StoredClientCase
from trellis_app.domain.models import (
    AuditEvent,
    CatalogueRow,
    ClientPack,
    ConnectionTest,
    Deleted,
    Job,
    JobState,
    ModelInfo,
    Org,
    OutsideProvider,
    PackVersion,
    Report,
    Run,
    Target,
    Token,
    TrellisChoice,
    User,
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

    def run(self, org_id: str, run_id: str) -> Run:
        """The run."""
        ...

    def run_cases(self, org_id: str, run_id: str) -> TestPack:
        """The frozen cases of the run."""
        ...

    def target(self, org_id: str, target_id: str) -> Target:
        """The target."""
        ...

    def allowed_providers(self, org_id: str) -> frozenset[str]:
        """The outside providers that may see this organisation's data now."""
        ...

    def save_manifest(self, org_id: str, manifest: RunManifest) -> None:
        """Remember how the run was started."""
        ...

    def manifest(self, org_id: str, run_id: str) -> RunManifest | None:
        """What was remembered, if the run has started."""
        ...

    def save_result(self, org_id: str, run_id: str, result: CaseResult) -> None:
        """Save one answer. A second result for the same case and repeat replaces the first."""
        ...

    def results(self, org_id: str, run_id: str) -> list[CaseResult]:
        """Every answer so far."""
        ...

    def count_request(
        self, org_id: str, target_id: str, now: datetime, cap: int
    ) -> datetime | None:
        """Count one request to a target. If the daily cap is used up: when one is free again."""
        ...


class ClientStore(WorkerStore, Protocol):
    """Everything a client owns. Every method is limited to one organisation."""

    def save_org(self, org: Org) -> None:
        """Create or replace."""
        ...

    def org(self, org_id: str) -> Org:
        """Read, or raise NotFound."""
        ...

    def orgs(self) -> list[Org]:
        """Every organisation (for housekeeping)."""
        ...

    def save_user(self, user: User) -> None:
        """Create or replace."""
        ...

    def users(self) -> list[User]:
        """Every account."""
        ...

    def save_token(self, token: Token, token_hash: str) -> None:
        """Remember a token by its hash."""
        ...

    def token(self, token_hash: str, now: datetime) -> Token | None:
        """The token, unless it is unknown or has expired."""
        ...

    def tokens(self, org_id: str) -> list[Token]:
        """The organisation's API tokens."""
        ...

    def delete_token(self, org_id: str, token_id: str) -> bool:
        """Revoke a token."""
        ...

    def delete_sessions(self) -> None:
        """Sign everyone out."""
        ...

    def save_target(self, target: Target) -> None:
        """Create or replace."""
        ...

    def targets(self, org_id: str) -> list[Target]:
        """All targets, by name."""
        ...

    def delete_target(self, org_id: str, target_id: str) -> None:
        """Remove."""
        ...

    def requests_today(self, org_id: str, target_id: str, now: datetime) -> int:
        """Requests to a target in the last 24 hours."""
        ...

    def save_pack(self, pack: ClientPack) -> None:
        """Create or replace."""
        ...

    def packs(self, org_id: str) -> list[ClientPack]:
        """All packs, by name."""
        ...

    def pack(self, org_id: str, pack_id: str) -> ClientPack:
        """Read, or raise NotFound."""
        ...

    def delete_pack(self, org_id: str, pack_id: str) -> None:
        """Remove a pack, its cases and versions."""
        ...

    def save_cases(self, org_id: str, pack_id: str, cases: Sequence[StoredClientCase]) -> None:
        """Create or replace by case id, keeping the order of the pack."""
        ...

    def cases(self, org_id: str, pack_id: str) -> list[StoredClientCase]:
        """The cases of a pack, in order."""
        ...

    def save_version(self, version: PackVersion, cases: Sequence[TestCase]) -> None:
        """Store a new version."""
        ...

    def versions(self, org_id: str, pack_id: str) -> list[PackVersion]:
        """Oldest first."""
        ...

    def version_cases(self, org_id: str, pack_id: str, version: int) -> list[TestCase]:
        """The cases of a version, or raise NotFound."""
        ...

    def save_run(self, run: Run, cases: TestPack, job: Job) -> None:
        """Store a new run and queue its job, together."""
        ...

    def runs(self, org_id: str) -> list[Run]:
        """Newest first."""
        ...

    def job(self, org_id: str, run_id: str) -> Job:
        """The job of a run."""
        ...

    def change_state(self, org_id: str, run_id: str, allowed: set[JobState], job: Job) -> bool:
        """Replace the job if it is in an allowed state, and take it from its worker."""
        ...

    def worker_seen(self) -> datetime | None:
        """When a worker last said it was alive."""
        ...

    def save_report(self, report: Report, content: str) -> None:
        """Keep an exported report."""
        ...

    def reports(self, org_id: str) -> list[Report]:
        """Newest first."""
        ...

    def report(self, org_id: str, report_id: str) -> tuple[Report, str]:
        """A report and its content."""
        ...

    def add_audit(self, event: AuditEvent) -> None:
        """Record an action."""
        ...

    def audit(self, org_id: str, limit: int) -> list[AuditEvent]:
        """Newest first."""
        ...

    def expire_answers(self, org_id: str, before: datetime, note: str) -> int:
        """Remove answers, traces, reasons and reports older than this; keep verdicts."""
        ...

    def delete_org_data(self, org_id: str) -> Deleted:
        """Remove everything but the account and settings, and overwrite it on disk."""
        ...


class SecretStore(Protocol):
    """Keeps target keys outside the database."""

    def put(self, org_id: str, target_id: str, key: str) -> None:
        """Save or replace."""
        ...

    def get(self, org_id: str, target_id: str) -> str | None:
        """Read, or None."""
        ...

    def delete(self, org_id: str, target_id: str) -> None:
        """Remove, if it is there."""
        ...


class Prober(Protocol):
    """Tries a connection."""

    async def probe(self, target: Target, key: str | None) -> ConnectionTest:
        """Send one harmless message."""
        ...


class CaseLibrary(Protocol):
    """Trellis' own cases, read only."""

    def catalogue(self) -> list[CatalogueRow]:
        """Every task, including those with no cases yet."""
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
