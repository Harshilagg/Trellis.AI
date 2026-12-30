"""Wires the services. The only module here that names concrete adapters."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from functools import cached_property
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from trellis_app.adapters.budgets import GuardBudgets
from trellis_app.adapters.check_catalogue import load_checks
from trellis_app.adapters.client_target import HttpProber
from trellis_app.adapters.secrets import KeychainSecrets
from trellis_app.ports import CaseLibrary, ModelBudgets, SecretStore
from trellis_app.services.accounts import AccountService
from trellis_app.services.audit import Audit
from trellis_app.services.checks import CheckService
from trellis_app.services.data import DataService
from trellis_app.services.overview import OverviewService
from trellis_app.services.packs import PackService
from trellis_app.services.results import ResultService
from trellis_app.services.runs import RunService
from trellis_app.services.targets import TargetService
from trellis_app.storage.sqlite_store import SqliteClientStore
from trellis_core.domain.errors import ConfigError
from trellis_core.graders import BUILTIN_GRADERS, JUDGED_CLAIMS, LLM_JUDGE
from trellis_core.graders.claims import judged_claims_factory
from trellis_core.graders.llm_judge import llm_judge_factory
from trellis_core.graders.pii import PiiType, find_pii
from trellis_core.guard.llm_guard import Budget, UsageLedger, load_models_file
from trellis_core.guard.llm_models import ModelsFile
from trellis_core.ports.evaluation import Clock
from trellis_core.registry import Registry
from trellis_core.reporting.html_reporter import HtmlReporter
from trellis_core.system.clock import SystemClock

# Domains reserved for examples (RFC 2606): nobody can have an address there. Only the upload
# check skips them; the no_pii grader doesn't, because planted test data looks like this.
RESERVED_DOMAINS = (".example", ".test", ".invalid")


def _kinds_of_pii(text: str) -> list[str]:
    """What may be real personal data in a test case."""
    return sorted(
        {
            kind.value
            for kind, value in find_pii(text, list(PiiType), [])
            if not (kind is PiiType.EMAIL and value.lower().endswith(RESERVED_DOMAINS))
        }
    )


class AppContainer:
    """Builds each service once.

    root: the Trellis checkout (config/ and the usage ledger). home: ~/.trellis.
    """

    def __init__(
        self,
        root: Path,
        home: Path,
        library: Callable[[], CaseLibrary],
        secrets: SecretStore | None = None,
        budgets: ModelBudgets | None = None,
        clock: Clock | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.root = root
        self.folder = home.expanduser().resolve() / "app"
        if self.folder.is_relative_to(root.resolve()):
            raise ConfigError(f"client data must stay outside the repo; move {home} elsewhere")
        self._library = library
        self.secrets: SecretStore = secrets or KeychainSecrets()
        self._budgets = budgets
        self.clock: Clock = clock or SystemClock()
        self._transport = transport
        self._env = os.environ if env is None else env

    @cached_property
    def store(self) -> SqliteClientStore:
        """The client store."""
        return SqliteClientStore(self.folder)

    @cached_property
    def models(self) -> ModelsFile:
        """config/models.yaml."""
        return load_models_file(self.root / "config" / "models.yaml")

    @property
    def usage_dir(self) -> Path:
        """The usage ledger shared with every other Trellis command."""
        return self.root / "data" / "cache" / "usage"

    def budget(self, run: str = "estimate") -> Budget:
        """Daily caps as they are now."""
        return Budget(self.models, UsageLedger(self.usage_dir / "requests.jsonl"), run)

    @property
    def budgets(self) -> ModelBudgets:
        """What is left of each model's day."""
        return self._budgets or GuardBudgets(self.budget, self._env)

    @cached_property
    def audit(self) -> Audit:
        """Audit log."""
        return Audit(self.store, self.clock)

    @cached_property
    def accounts(self) -> AccountService:
        """The default user, and API tokens."""
        return AccountService(self.store, self.audit, self.clock)

    @cached_property
    def targets(self) -> TargetService:
        """Targets."""
        hosts = (urlsplit(p.base_url).hostname for p in self.models.providers.values())
        return TargetService(
            self.store,
            self.secrets,
            HttpProber(self._transport),
            self.audit,
            self.clock,
            frozenset(h for h in hosts if h),
        )

    @cached_property
    def checks(self) -> CheckService:
        """Ready-made checks."""
        graders = Registry("grader", BUILTIN_GRADERS)
        graders.register(JUDGED_CLAIMS, judged_claims_factory(None))
        return CheckService(load_checks(), lambda spec: graders.get(spec.type)(spec))

    @cached_property
    def packs(self) -> PackService:
        """Client packs."""
        graders = Registry("grader", BUILTIN_GRADERS)
        graders.register(LLM_JUDGE, llm_judge_factory(None))
        return PackService(
            self.store,
            self.audit,
            self.clock,
            lambda spec: graders.get(spec.type)(spec),
            _kinds_of_pii,
            self.checks,
        )

    @cached_property
    def runs(self) -> RunService:
        """Runs."""
        return RunService(
            self.store,
            self.packs,
            self._library(),
            self.budgets,
            self.audit,
            self.clock,
            self.checks,
        )

    @cached_property
    def results(self) -> ResultService:
        """Results."""
        return ResultService(self.store, HtmlReporter(), self.audit, self.clock, self.checks)

    @cached_property
    def overviews(self) -> OverviewService:
        """Summaries."""
        return OverviewService(self.store, self.targets, self.runs, self.results)

    @cached_property
    def data(self) -> DataService:
        """Data controls."""
        return DataService(
            self.store, self.secrets, self.budgets, self.runs, self.audit, self.clock
        )
