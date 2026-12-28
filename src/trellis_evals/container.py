"""Composition root: the ONLY module that knows concrete adapters and wires use cases."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType

import httpx

from trellis_evals.adapters.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_evals.adapters.graders.llm_judge import llm_judge_factory
from trellis_evals.adapters.importers import BUILTIN_IMPORTERS
from trellis_evals.adapters.judges.openai_judge import OpenAIJudge
from trellis_evals.adapters.reporting import BUILTIN_REPORTERS
from trellis_evals.adapters.storage.csv_label_reader import CsvLabelSource
from trellis_evals.adapters.storage.jsonl_pack_repository import JsonlPackRepository
from trellis_evals.adapters.storage.jsonl_result_store import JsonlResultStore
from trellis_evals.adapters.storage.sqlite_cache import SqliteCache
from trellis_evals.adapters.system.clock import SystemClock
from trellis_evals.adapters.targets import BUILTIN_TARGETS
from trellis_evals.adapters.targets._factory import TargetDeps, secret_from_env
from trellis_evals.adapters.targets.cost import ApproxTokenCounter, PriceTableCostEstimator
from trellis_evals.adapters.targets.openai_compatible import OpenAICompatibleTarget
from trellis_evals.adapters.targets.retry import RetryingTarget
from trellis_evals.application.caching_judge import CachingJudge
from trellis_evals.application.calibrate_judge import CalibrateJudge
from trellis_evals.application.case_executor import CaseExecutor
from trellis_evals.application.generate_report import GenerateReport
from trellis_evals.application.import_dataset import ImportDataset
from trellis_evals.application.run_evaluation import RunEvaluation
from trellis_evals.application.validate_pack import ValidatePack
from trellis_evals.config import AppConfig
from trellis_evals.domain.errors import ConfigError
from trellis_evals.domain.models import GraderSpec
from trellis_evals.domain.ports import Clock, Grader, Judge, Target
from trellis_evals.registry import GraderRegistry, ImporterRegistry, Registry

JUDGE_TARGET_NAME = "judge"


class Container:
    """Builds adapters lazily from config and hands use cases their ports.

    Use as an async context manager so the shared HTTP client and cache get closed.
    """

    def __init__(
        self,
        config: AppConfig,
        env: Mapping[str, str] | None = None,
        no_judge: bool = False,
        clock: Clock | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config
        self._env = env if env is not None else os.environ
        self._no_judge = no_judge
        self.clock: Clock = clock or SystemClock()
        # transport: trellis_core's GuardedTransport when running free-tier models
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0), transport=transport)
        self._targets: dict[str, Target] = {}
        self._judge: Judge | None = None
        self._judge_built = False
        self._cache: SqliteCache | None = None
        self._graders: GraderRegistry | None = None
        self.target_registry = Registry("target type", BUILTIN_TARGETS)
        self.importer_registry: ImporterRegistry = Registry("dataset", BUILTIN_IMPORTERS)

    @classmethod
    def offline(cls) -> Container:
        """Default config, no env secrets, no judge: for tests and offline tooling."""
        return cls(AppConfig(), env={}, no_judge=True)

    async def __aenter__(self) -> Container:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self._client.aclose()
        if self._cache is not None:
            self._cache.close()

    # ----- graders -------------------------------------------------------------------------
    def grader_registry(self) -> GraderRegistry:
        """Built-in code graders plus llm_judge bound to the (optional) judge."""
        if self._graders is None:
            self._graders = Registry("grader", BUILTIN_GRADERS)
            self._graders.register(LLM_JUDGE, llm_judge_factory(self.judge()))
        return self._graders

    def build_grader(self, spec: GraderSpec) -> Grader:
        """GraderFactory used by the application layer."""
        return self.grader_registry().get(spec.type)(spec)

    # ----- targets & judge -----------------------------------------------------------------
    def target(self, name: str) -> Target:
        """Resolve a configured target by name, wrapped with retries and timeouts."""
        if name not in self._targets:
            cfg = self.config.targets.get(name)
            if cfg is None:
                known = ", ".join(sorted(self.config.targets))
                raise ConfigError(f"unknown target '{name}' (configured: {known})")
            build = self.target_registry.get(cfg.type)
            inner = build(name, cfg.settings(), TargetDeps(client=self._client, env=self._env))
            self._targets[name] = RetryingTarget(
                inner, max_attempts=cfg.max_attempts, timeout_s=cfg.timeout_s
            )
        return self._targets[name]

    def judge(self) -> Judge | None:
        """The cached LLM judge, or None if not configured or --no-judge was given."""
        if self._judge_built:
            return self._judge
        self._judge_built = True
        cfg = self.config.judge
        if cfg is None or self._no_judge:
            return None
        params: dict[str, object] = {"temperature": 0, **cfg.params}
        if cfg.json_mode:
            params["response_format"] = {"type": "json_object"}
        llm = OpenAICompatibleTarget(
            name=JUDGE_TARGET_NAME,
            client=self._client,
            base_url=cfg.base_url,
            model=cfg.model,
            api_key=secret_from_env(self._env, cfg.api_key_env, "judge"),
            params=params,
        )
        retrying = RetryingTarget(llm, max_attempts=cfg.max_attempts, timeout_s=cfg.timeout_s)
        self._cache = SqliteCache(self.config.run.cache_path)
        self._judge = CachingJudge(
            OpenAIJudge(
                retrying,
                model=cfg.model,
                prompt_version=cfg.prompt_version,
                max_attempts=cfg.max_attempts,
            ),
            self._cache,
        )
        return self._judge

    # ----- storage -------------------------------------------------------------------------
    def result_store(self, base_dir: Path | None = None) -> JsonlResultStore:
        """Result store rooted at base_dir (defaults to run.output_dir)."""
        return JsonlResultStore(base_dir or self.config.run.output_dir)

    # ----- use cases -----------------------------------------------------------------------
    def validate_pack(self) -> ValidatePack:
        """ValidatePack wired with the JSONL repository and grader registry."""
        return ValidatePack(JsonlPackRepository(), self.build_grader)

    def run_evaluation(
        self, base_dir: Path | None = None, concurrency: int | None = None
    ) -> RunEvaluation:
        """RunEvaluation wired with every port it needs."""
        executor = CaseExecutor(
            ApproxTokenCounter(), PriceTableCostEstimator(self.config.prices), self.clock
        )
        judge = self.judge()
        return RunEvaluation(
            validator=self.validate_pack(),
            store=self.result_store(base_dir),
            resolve_target=self.target,
            executor=executor,
            clock=self.clock,
            concurrency=concurrency or self.config.run.concurrency,
            judge_identity=judge.identity if judge else None,
        )

    def generate_report(self, base_dir: Path | None = None) -> GenerateReport:
        """GenerateReport wired with every built-in reporter."""
        reporters = [build() for _, build in BUILTIN_REPORTERS]
        return GenerateReport(self.result_store(base_dir), JsonlPackRepository(), reporters)

    def calibrate_judge(self, base_dir: Path | None = None) -> CalibrateJudge:
        """CalibrateJudge reading human labels from CSV."""
        return CalibrateJudge(self.result_store(base_dir), CsvLabelSource(), LLM_JUDGE)

    def import_dataset(self) -> ImportDataset:
        """ImportDataset wired with the built-in importers and the JSONL pack repository."""
        return ImportDataset(
            lambda name: self.importer_registry.get(name)(),
            JsonlPackRepository(),
            self.build_grader,
        )
