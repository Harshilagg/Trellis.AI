"""Interfaces (ports) the application depends on; adapters implement them.

Ports are deliberately small (Interface Segregation): a Target only sends requests,
cost and token counting are separate, and the Judge knows nothing about caching.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from trellis_core.domain.claims import ClaimCheck, ClaimsRequest, SaidCheck
from trellis_core.domain.reports import RenderedReport, RunManifest, RunReport
from trellis_core.domain.results import (
    CaseResult,
    GradeResult,
    GraderSpec,
    HumanLabel,
    JudgeIdentity,
    JudgeRequest,
    Message,
    TargetRequest,
    TargetResponse,
    TestCase,
    TestPack,
    TokenUsage,
)
from trellis_core.domain.traces import Trace


@runtime_checkable
class Target(Protocol):
    """Sends one test input to a system under test and returns its answer."""

    @property
    def name(self) -> str:
        """Unique, human-readable target name used in reports."""
        ...

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Return the answer, or raise TargetError."""
        ...


@runtime_checkable
class TokenCounter(Protocol):
    """Estimates tokens when a target does not report usage."""

    def count(self, text: str) -> int:
        """Return an approximate token count for text."""
        ...


@runtime_checkable
class CostEstimator(Protocol):
    """Turns token usage into an estimated USD cost for a target."""

    def estimate(self, target_name: str, usage: TokenUsage) -> float | None:
        """Return cost in USD, or None if no price is known."""
        ...


@runtime_checkable
class Grader(Protocol):
    """Decides whether one answer passes one check."""

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Grade answer for case. Must not raise for ordinary bad answers."""
        ...


@runtime_checkable
class TraceGrader(Grader, Protocol):
    """A grader that can also read what an agent did. Used only when a trace exists."""

    async def grade_trace(self, case: TestCase, answer: str, trace: Trace) -> GradeResult:
        """Grade the answer together with the agent's trace."""
        ...


@runtime_checkable
class ConversationGrader(Grader, Protocol):
    """A grader that reads every turn, and the trace if there is one."""

    async def grade_conversation(
        self, case: TestCase, answer: str, trace: Trace | None, messages: Sequence[Message]
    ) -> GradeResult:
        """Grade the conversation. messages is empty if only the last answer is known."""
        ...


GraderFactory = Callable[[GraderSpec], Grader]
"""Builds a configured Grader from a GraderSpec (validating its params)."""


@runtime_checkable
class Judge(Protocol):
    """Asks an LLM to grade an answer against a rubric."""

    @property
    def identity(self) -> JudgeIdentity:
        """Model + prompt version, part of the cache key."""
        ...

    async def judge(self, request: JudgeRequest) -> GradeResult:
        """Return a verdict, or raise JudgeError."""
        ...


@runtime_checkable
class ClaimsJudge(Protocol):
    """Asks an LLM for claims with quotes."""

    async def ask(self, request: ClaimsRequest) -> dict[ClaimCheck, SaidCheck]:
        """What it said for each check, unverified. Raises JudgeError."""
        ...


@runtime_checkable
class Cache(Protocol):
    """Key/value store for grade results (used for the judge cache)."""

    def get(self, key: str) -> GradeResult | None:
        """Return the cached value or None."""
        ...

    def put(self, key: str, value: GradeResult) -> None:
        """Store a value under key."""
        ...


@runtime_checkable
class PackRepository(Protocol):
    """Loads and saves test packs."""

    def load(self, ref: str) -> TestPack:
        """Load a pack, raising PackValidationError if malformed."""
        ...

    def save(self, pack: TestPack, ref: str) -> None:
        """Persist a pack (used by importers)."""
        ...


@runtime_checkable
class ResultStore(Protocol):
    """Persists a run's results incrementally so runs can resume and be reported."""

    def create_run(self, manifest: RunManifest) -> None:
        """Create storage for a new run and record its manifest."""
        ...

    def load_manifest(self, run_id: str) -> RunManifest:
        """Load a run's manifest, raising RunNotFoundError if absent."""
        ...

    def append(self, run_id: str, result: CaseResult) -> None:
        """Durably append one result (called as soon as it is available)."""
        ...

    def load_results(self, run_id: str) -> list[CaseResult]:
        """Load every result recorded so far for a run."""
        ...

    def write_artifact(self, run_id: str, filename: str, content: str) -> None:
        """Store a rendered artifact (report) alongside the run."""
        ...


@runtime_checkable
class Reporter(Protocol):
    """Renders a run report into one output format. Pure: no I/O."""

    def render(self, report: RunReport) -> RenderedReport:
        """Return the rendered filename and content."""
        ...


@runtime_checkable
class LabelSource(Protocol):
    """Loads human pass/fail labels for judge calibration."""

    def load(self, ref: str) -> list[HumanLabel]:
        """Load labels from ref (e.g. a CSV path)."""
        ...


@runtime_checkable
class DatasetImporter(Protocol):
    """Samples cases from a public dataset and maps them to TestCases."""

    @property
    def name(self) -> str:
        """Short dataset name used on the CLI."""
        ...

    def sample(self, n: int, seed: int) -> list[TestCase]:
        """Return up to n mapped cases, deterministically for a given seed."""
        ...


@runtime_checkable
class Clock(Protocol):
    """Wall and monotonic time, injectable for deterministic tests."""

    def now(self) -> datetime:
        """Current timezone-aware wall-clock time."""
        ...

    def monotonic(self) -> float:
        """Monotonic seconds, for measuring durations."""
        ...


TargetResolver = Callable[[str], Target]
"""Looks up a configured Target by name (raises ConfigError if unknown)."""


@runtime_checkable
class ProgressListener(Protocol):
    """Receives run progress so a UI can display it; the use case never prints."""

    def on_start(self, total: int, already_done: int) -> None:
        """Called once with the number of executions planned and already completed."""
        ...

    def on_result(self, result: CaseResult) -> None:
        """Called after each case result is stored."""
        ...
