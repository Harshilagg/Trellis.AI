"""Engine composition root: the only core module that names concrete adapters.

Products (trellis_evals, trellis_security, ...) subclass `EngineContainer` to add their own
graders or use cases.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from pathlib import Path
from types import TracebackType
from typing import Self

import httpx

from trellis_core.config.logs import redact
from trellis_core.config.settings import AppConfig
from trellis_core.domain.errors import ConfigError
from trellis_core.domain.results import GraderSpec
from trellis_core.engine.caching_judge import CachingJudge
from trellis_core.engine.calibrate_judge import CalibrateJudge
from trellis_core.engine.case_executor import CaseExecutor
from trellis_core.engine.generate_report import GenerateReport
from trellis_core.engine.regrade_run import RegradeRun
from trellis_core.engine.run_evaluation import RunEvaluation
from trellis_core.engine.validate_pack import ValidatePack
from trellis_core.graders import BUILTIN_GRADERS, JUDGED_CLAIMS, LLM_JUDGE
from trellis_core.graders.claims import judged_claims_factory
from trellis_core.graders.llm_judge import llm_judge_factory
from trellis_core.judges.claims_judge import OpenAIClaimsJudge, SharedClaimsJudge
from trellis_core.judges.openai_judge import OpenAIJudge
from trellis_core.ports.evaluation import ClaimsJudge, Clock, Grader, Judge, Target
from trellis_core.registry import GraderRegistry, Registry
from trellis_core.reporting import BUILTIN_REPORTERS
from trellis_core.storage.csv_label_reader import CsvLabelSource
from trellis_core.storage.jsonl_result_store import JsonlResultStore
from trellis_core.storage.pack_sources import PackSources
from trellis_core.storage.sqlite_cache import SqliteCache
from trellis_core.system.clock import SystemClock
from trellis_core.targets import BUILTIN_TARGETS
from trellis_core.targets._factory import TargetDeps, secret_from_env
from trellis_core.targets.cost import ApproxTokenCounter, PriceTableCostEstimator
from trellis_core.targets.openai_compatible import OpenAICompatibleTarget
from trellis_core.targets.retry import RetryingTarget

JUDGE_TARGET_NAME = "judge"


class EngineContainer:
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
        clean: Callable[[str], str] = redact,
    ) -> None:
        """clean: takes keys out of the passages and steps an AI grader is shown."""
        self._clean = clean
        self.config = config
        self._env = env if env is not None else os.environ
        self._no_judge = no_judge
        self.clock: Clock = clock or SystemClock()
        # transport: trellis_core's GuardedTransport when running free-tier models
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(120.0), transport=transport)
        self._targets: dict[str, Target] = {}
        self._judge: Judge | None = None
        self._claims: ClaimsJudge | None = None
        self._judge_built = False
        self._cache: SqliteCache | None = None
        self._graders: GraderRegistry | None = None
        self.target_registry = Registry("target type", BUILTIN_TARGETS)

    @classmethod
    def offline(cls) -> Self:
        """Default config, no env secrets, no judge: for tests and offline tooling."""
        return cls(AppConfig(), env={}, no_judge=True)

    async def __aenter__(self) -> Self:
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
            self._graders.register(JUDGED_CLAIMS, judged_claims_factory(self._claims))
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
        self._claims = SharedClaimsJudge(
            OpenAIClaimsJudge(retrying, cfg.max_attempts, clean=self._clean)
        )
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
        return ValidatePack(PackSources(), self.build_grader)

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

    def regrade_run(self, base_dir: Path | None = None) -> RegradeRun:
        """RegradeRun over stored results; needs no target."""
        return RegradeRun(self.validate_pack(), self.result_store(base_dir))

    def generate_report(self, base_dir: Path | None = None) -> GenerateReport:
        """GenerateReport wired with every built-in reporter."""
        reporters = [build() for _, build in BUILTIN_REPORTERS]
        return GenerateReport(self.result_store(base_dir), PackSources(), reporters)

    def calibrate_judge(self, base_dir: Path | None = None) -> CalibrateJudge:
        """CalibrateJudge reading human labels from CSV."""
        return CalibrateJudge(self.result_store(base_dir), CsvLabelSource(), LLM_JUDGE)
