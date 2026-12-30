"""Immutable models describing runs and their aggregated outcomes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from trellis_core.domain.results import CaseResult, Frozen, JudgeIdentity


class RunManifest(Frozen):
    """What was run: pack, targets, repeats, judge. Written before any case runs."""

    run_id: str
    pack_name: str
    pack_ref: str
    targets: list[str]
    repeats: int = Field(ge=1)
    created_at: datetime
    judge: JudgeIdentity | None = None
    label: str | None = None  # e.g. "Preview: 30 cases, wide confidence intervals"
    system_prompt: str | None = None  # sent before every case
    # target -> why it was skipped the last time this run was started or resumed
    skipped_models: dict[str, str] = Field(default_factory=dict)


class Stats(Frozen):
    """Pass/fail/skip counts for a group of case results."""

    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    not_answered: int = 0  # the target was unavailable; never part of a pass rate

    @property
    def decided(self) -> int:
        """Results with a pass/fail verdict (errors count as failures)."""
        return self.passed + self.failed + self.errors

    @property
    def unanswered(self) -> bool:
        """No answer at all: the target was never really tested."""
        return self.errors + self.not_answered == self.total

    @property
    def pass_rate(self) -> float | None:
        """Passed / decided, or None if nothing was decided."""
        return self.passed / self.decided if self.decided else None

    @property
    def ci95(self) -> tuple[float, float] | None:
        """95% Wilson score interval for the pass rate, or None if nothing was decided."""
        return wilson_interval(self.passed, self.decided)


Z_95 = 1.959963984540054


def wilson_interval(passed: int, n: int, z: float = Z_95) -> tuple[float, float] | None:
    """Wilson score interval: well-behaved for small n and rates near 0 or 1."""
    if n <= 0:
        return None
    p = passed / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


class TargetSummary(Frozen):
    """Aggregated metrics for one target in a run."""

    target: str
    overall: Stats
    by_category: dict[str, Stats]
    by_grader: dict[str, Stats]
    # metadata key (topic, language, ...) -> value -> stats; empty when the pack is unknown
    by_metadata: dict[str, dict[str, Stats]] = Field(default_factory=dict)
    latency_p50_ms: float | None = None
    latency_p95_ms: float | None = None
    total_cost_usd: float | None = None
    cost_per_1k_requests_usd: float | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    consistency: float | None = None


class RunSummary(Frozen):
    """Top-level summary of a run, one TargetSummary per target."""

    run_id: str
    pack_name: str
    created_at: datetime
    repeats: int
    targets: list[TargetSummary]

    def for_target(self, name: str) -> TargetSummary | None:
        """Find the summary for a target by name."""
        return next((t for t in self.targets if t.target == name), None)


class ReadyMadeRow(Frozen):
    """How one ready-made check went, for a report."""

    name: str
    metric: str
    counts: bool  # in the score
    by_target: dict[str, Stats]
    failures: list[tuple[str, str, str]] = Field(default_factory=list)  # case, target, reason
    not_checked: dict[str, dict[str, int]] = Field(default_factory=dict)  # target: why: how often
    ai: bool = False  # answered by an AI grader


class RunReport(Frozen):
    """Everything a reporter needs to render a run."""

    manifest: RunManifest
    summary: RunSummary
    results: list[CaseResult]
    case_inputs: dict[str, str] = Field(default_factory=dict)
    case_contexts: dict[str, list[str]] = Field(default_factory=dict)
    case_metadata: dict[str, dict[str, Any]] = Field(default_factory=dict)
    method: list[str] = Field(default_factory=list)  # how it was tested, one point per line
    checked: dict[str, dict[str, Stats]] = Field(default_factory=dict)  # category -> target
    ready_made: list[ReadyMadeRow] = Field(default_factory=list)


class RenderedReport(Frozen):
    """Output of a reporter: a filename and its text content."""

    filename: str
    content: str


class Regression(Frozen):
    """A metric that dropped by more than the allowed threshold between two runs."""

    target: str
    scope: str  # "overall" or "category:<name>"
    before: float
    after: float

    @property
    def drop(self) -> float:
        """How much the pass rate fell (positive = worse)."""
        return self.before - self.after


class CaseFlip(Frozen):
    """A case whose verdict changed between two runs."""

    case_id: str
    target: str
    before: str
    after: str


class ComparisonResult(Frozen):
    """Result of comparing a baseline run with a candidate run."""

    baseline_run: str
    candidate_run: str
    max_drop: float
    regressions: list[Regression]
    newly_failing: list[CaseFlip]
    newly_passing: list[CaseFlip]
    missing_targets: list[str]
    unanswered_targets: list[str] = Field(default_factory=list)  # no answers in the candidate

    @property
    def has_regression(self) -> bool:
        """True if any pass rate dropped beyond max_drop."""
        return bool(self.regressions)


class AgreementStats(Frozen):
    """Judge-vs-human agreement for calibration."""

    n: int
    agreement: float | None
    cohens_kappa: float | None
    true_positive: int
    true_negative: int
    false_positive: int  # judge passed, human failed
    false_negative: int  # judge failed, human passed
    unmatched_labels: int
