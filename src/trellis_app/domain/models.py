"""Everything kept in the client store. Each record belongs to one workspace."""

from __future__ import annotations

import re
import uuid
from collections.abc import Set
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from urllib.parse import urljoin, urlsplit

from pydantic import Field, field_validator, model_validator

from trellis_core.config.logs import SECRET_SHAPES
from trellis_core.domain.cases import Frozen
from trellis_core.domain.enums import CheckCategory, Verdict
from trellis_core.domain.results import ClaimResult
from trellis_core.targets._traces import TRACE_KEY


def new_id(prefix: str) -> str:
    """A random id such as run_3f9c0a1b2c4d."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


Name = Annotated[str, Field(min_length=1, max_length=100)]


# ---------------------------------------------------------------- workspace


class WorkspaceSettings(Frozen):
    """What a client decides about their data."""

    retention_days: int = Field(default=30, ge=1, le=365)  # for answers and traces
    # Let outside models (the judge, or models chosen for a run) see this workspace's data.
    # Off until the client agrees, and then only for the providers they name.
    allow_outside_processing: bool = False
    outside_providers: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("outside_providers")
    @classmethod
    def _in_order(cls, names: list[str]) -> list[str]:
        return sorted(set(names))

    @property
    def allowed_providers(self) -> frozenset[str]:
        """Who may receive this workspace's data now."""
        return frozenset(self.outside_providers if self.allow_outside_processing else ())


class OutsideProvider(Frozen):
    """A company whose models Trellis can call, and whether client data may go there."""

    name: str
    can_be_allowed: bool  # its terms say it doesn't train on API data
    terms_say: str
    terms_url: str | None = None
    checked: date | None = None


class Products(Frozen):
    """Which products a workspace has switched on."""

    evals: bool = True
    security: bool = False


class Workspace(Frozen):
    """One client."""

    id: str
    name: Name
    settings: WorkspaceSettings = WorkspaceSettings()
    products: Products = Products()
    created_at: datetime


class User(Frozen):
    """A person. There is no sign-in yet, so there is one per workspace."""

    id: str
    workspace_id: str
    name: Name


class Token(Frozen):
    """An API token. Only its hash is stored."""

    id: str
    workspace_id: str
    user_id: str
    kind: Literal["api"] = "api"
    name: str
    created_at: datetime
    expires_at: datetime | None = None


class Context(Frozen):
    """Who is asking. Every service call takes one."""

    workspace_id: str
    user_id: str
    actor: str


# ---------------------------------------------------------------- targets


class TargetKind(StrEnum):
    """What the system is. It decides warnings and retries, not how it is called."""

    MODEL = "model"
    CHATBOT = "chatbot"
    RAG = "rag"
    AGENT = "agent"
    MCP = "mcp"


ACTS = frozenset({TargetKind.AGENT, TargetKind.MCP})  # may change things when asked


class Environment(StrEnum):
    """Whether real customers use it."""

    TEST = "test"
    PRODUCTION = "production"


class RequestFormat(StrEnum):
    """How a question is sent."""

    OPENAI = "openai"
    CUSTOM = "custom"


SLOTS = ("question", "history", "session_id", "system_prompt", "context")
SLOT = re.compile(r"\{(\w+)\}")
HEADER = re.compile(r"^[A-Za-z0-9-]+$")


def slots_in(template: Any) -> set[str]:
    """Every {slot} named anywhere in a request template."""
    if isinstance(template, dict):
        return set().union(*(slots_in(v) for v in template.values()))
    if isinstance(template, list):
        return set().union(*(slots_in(v) for v in template))
    return set(SLOT.findall(template)) if isinstance(template, str) else set()


class TargetInput(Frozen):
    """How to reach a client's AI system. The key is sent separately and never returned."""

    name: Name
    kind: TargetKind = TargetKind.CHATBOT
    environment: Environment = Environment.TEST
    url: str = Field(max_length=2000)
    method: Literal["GET", "POST", "PUT", "PATCH"] = "POST"
    auth_header: str | None = "Authorization"
    auth_prefix: str = "Bearer "  # put before the key, only in the Authorization header
    request_format: RequestFormat = RequestFormat.OPENAI
    model: str | None = None  # OpenAI format: the model name to ask for
    request_template: dict[str, Any] | None = None  # custom format
    answer_path: str | None = None  # custom format, e.g. $.data.reply; None = not known yet
    trace_path: str | None = None  # OpenAI format: trellis_trace unless set
    timeout_s: float = Field(default=60.0, gt=0, le=600)
    daily_request_cap: int = Field(default=500, ge=1, le=100_000)
    system_prompt: str | None = None
    context: str | None = None
    store_traces: bool = True
    # Called once before a run, so every run finds the same data. A path, or a full address.
    reset_url: str | None = Field(default=None, max_length=2000)
    reset_method: Literal["POST", "GET", "PUT", "PATCH", "DELETE"] = "POST"

    @field_validator("reset_url")
    @classmethod
    def _reset_address(cls, url: str | None) -> str | None:
        if url is None or (url.startswith("/") and not url.startswith("//")):
            return url
        return cls._plain_url(url)

    @field_validator("url")
    @classmethod
    def _plain_url(cls, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("give a full http:// or https:// address")
        if parts.username or parts.password:
            raise ValueError("don't put a user name or password in the address")
        return url

    @field_validator("auth_header")
    @classmethod
    def _header_name(cls, header: str | None) -> str | None:
        if header is not None and not HEADER.match(header):
            raise ValueError("a header name has only letters, digits and hyphens")
        return header

    @model_validator(mode="after")
    def _complete(self) -> TargetInput:
        parts = (self.url, self.reset_url, self.request_template, self.system_prompt, self.context)
        text = " ".join(map(str, parts))
        if SECRET_SHAPES.search(text):
            raise ValueError("this contains something like a key; put it in the key field instead")
        if self.request_format is RequestFormat.OPENAI:
            if not self.model:
                raise ValueError("the OpenAI format needs a model name")
            if self.method != "POST":
                raise ValueError("the OpenAI format uses POST")
            return self
        if not self.request_template:
            raise ValueError("a custom format needs request_template")
        slots = slots_in(self.request_template)
        if "question" not in slots:
            raise ValueError("request_template needs a {question} slot")
        if unknown := sorted(slots - set(SLOTS)):
            raise ValueError(f"unknown slots {unknown}; use {', '.join(SLOTS)}")
        for slot in ("system_prompt", "context"):
            if getattr(self, slot) and slot not in slots:
                raise ValueError(f"{slot} is set, but request_template has no {{{slot}}} slot")
        return self

    @property
    def reset_address(self) -> str | None:
        """The full address of the reset, if there is one."""
        return urljoin(self.url, self.reset_url) if self.reset_url else None

    @property
    def reset_in_words(self) -> str:
        """The reset without its query, which may hold something private."""
        return f"{self.reset_method} {(self.reset_address or '').split('?')[0]}"

    def has_slot(self, slot: str) -> bool:
        """Whether this part of a request reaches the system."""
        if self.request_format is RequestFormat.OPENAI:
            return True
        return slot in slots_in(self.request_template)

    @property
    def is_ready(self) -> bool:
        """Whether Trellis knows where the answer is. Only then can it be run."""
        return self.request_format is RequestFormat.OPENAI or bool(self.answer_path)

    @property
    def keeps_conversation(self) -> bool:
        """Whether a second turn can refer to the first."""
        return self.has_slot("history") or self.has_slot("session_id")

    @property
    def trace_at(self) -> str | None:
        """Where to look for a trace."""
        if self.request_format is RequestFormat.OPENAI:
            return self.trace_path or TRACE_KEY
        return self.trace_path


class Target(TargetInput):
    """A stored target."""

    id: str
    workspace_id: str
    user_id: str
    has_key: bool = False
    created_at: datetime
    updated_at: datetime


class TargetUsage(Frozen):
    """What is left of a target's daily limit."""

    target_id: str
    name: str
    limit: int
    left: int


class AnswerPlace(Frozen):
    """A text in a reply that may be the answer."""

    path: str
    text: str


class ConnectionTest(Frozen):
    """What happened when Trellis said hello."""

    ok: bool
    reason: str  # plain words
    status_code: int | None = None
    answer: str | None = None
    has_trace: bool = False
    raw_reply: str | None = None  # secrets removed, long replies cut
    latency_ms: float = 0.0
    answer_places: list[AnswerPlace] = Field(default_factory=list)  # when no answer was found
    answer_path_saved: str | None = None  # found by itself, and saved with the system


class Asked(Frozen):
    """What a system said to one question."""

    ok: bool
    reason: str
    answer: str | None = None
    trace: dict[str, Any] | None = None
    latency_ms: float = 0.0


class PlaygroundReply(Asked):
    """The answer to one question from the playground. Nothing of it is stored."""

    left_today: int


# ---------------------------------------------------------------- ready-made checks


class ChosenCheck(Frozen):
    """A ready-made check that is switched on, for a pack or for one run."""

    check: str
    settings: dict[str, Any] = Field(default_factory=dict)
    counts: bool = False  # a failure fails the case; otherwise it is only shown


class ReadyCheck(Frozen):
    """A check that works on any answer, without anything written in the case."""

    id: str
    name: str
    metric: str  # what this is usually called
    about: str
    needs: str  # what it can't do without
    category: CheckCategory
    settings: list[str] = Field(default_factory=list)  # what can be set
    ai: bool = False  # answered by the AI grader, so it takes requests and can be wrong


class CheckSet(Frozen):
    """A starting choice of checks for one kind of system."""

    name: str
    checks: list[str]


class CheckEntry(ReadyCheck):
    """A check with the grader that does the work."""

    grader: str
    params: dict[str, Any] = Field(default_factory=dict)  # that nobody can change


class CheckCatalogue(Frozen):
    """All checks, as written in the catalogue file."""

    checks: list[CheckEntry]
    sets: list[CheckSet]


class ReadyChecks(Frozen):
    """Everything that can be switched on."""

    checks: list[ReadyCheck]
    sets: list[CheckSet]


# ---------------------------------------------------------------- client packs


class ClientPack(Frozen):
    """A client's own collection of cases."""

    id: str
    workspace_id: str
    user_id: str
    name: Name
    checks: list[ChosenCheck] = Field(default_factory=list)  # what its runs start with
    created_at: datetime


class PackVersion(Frozen):
    """The accepted cases of a pack at one moment. Never changed."""

    pack_id: str
    workspace_id: str
    user_id: str
    version: int = Field(ge=1)
    fingerprint: str
    cases: int
    created_at: datetime


# ---------------------------------------------------------------- runs


class TrellisChoice(Frozen):
    """Trellis cases to use: a sector, or part of one."""

    sector: str
    subsector: str | None = None
    task: str | None = None


class PackChoice(Frozen):
    """A client pack. Without a version, its accepted cases as they are now."""

    pack_id: str
    version: int | None = Field(default=None, ge=1)


class CatalogueRow(Frozen):
    """One task of the Trellis catalogue."""

    sector: str
    subsector: str
    task: str
    status: str  # active, or later (planned)
    cases: int  # that a client can run

    @property
    def is_gap(self) -> bool:
        """Nothing to run here yet."""
        return self.cases == 0


class ModelInfo(Frozen):
    """A free model and what is left of its budget."""

    name: str
    maker: str
    provider: str
    ready: bool  # its key is set up on this computer
    limit: int  # requests a day
    left: int
    provider_limit: int | None = None  # shared by all models of the provider
    provider_left: int | None = None


class RunSpec(Frozen):
    """What to run. Exactly one of target_id and models."""

    target_id: str | None = None
    models: list[str] = Field(default_factory=list, max_length=10)
    trellis: list[TrellisChoice] = Field(default_factory=list)
    client_pack: PackChoice | None = None
    max_cases: int | None = Field(default=None, ge=1)
    repeats: int = Field(default=1, ge=1, le=10)
    judge: bool = False
    system_prompt: str | None = None  # instead of the target's own
    context: str | None = None  # instead of the target's own
    release_label: str | None = Field(default=None, max_length=100)
    # ready-made checks; None = those of the client pack. A started run says which it used
    checks: list[ChosenCheck] | None = None

    @model_validator(mode="after")
    def _one_subject(self) -> RunSpec:
        if bool(self.target_id) == bool(self.models):
            raise ValueError("choose one target, or one or more models")
        if len(set(self.models)) != len(self.models):
            raise ValueError("a model is listed twice")
        if not self.trellis and self.client_pack is None:
            raise ValueError("choose sample cases, a client pack, or both")
        return self

    @property
    def holds_client_data(self) -> bool:
        """Whether models in this run would see something of the client's."""
        return bool(self.target_id or self.client_pack or self.context or self.system_prompt)


class RequestEstimate(Frozen):
    """Requests to one system, and how they fit its daily limit."""

    name: str
    purpose: Literal["target", "model", "judge"]
    requests: int
    left_today: int
    daily_limit: int
    days: int  # 1 = fits in what is left today


class Estimate(Frozen):
    """What a run will take. Retries can add a few requests."""

    cases: int
    answers: int
    requests: list[RequestEstimate]
    days: int
    in_words: str
    warnings: list[str] = Field(default_factory=list)


class JobState(StrEnum):
    """Where a run is."""

    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused_for_quota"
    DONE = "done"
    FAILED = "failed"
    TARGET_UNAVAILABLE = "target_unavailable"  # stopped, because the client's system is down
    CANCELLED = "cancelled"


OPEN_STATES = frozenset({JobState.QUEUED, JobState.RUNNING, JobState.PAUSED})


class Run(Frozen):
    """One run and the frozen facts it was started with."""

    id: str
    workspace_id: str
    user_id: str
    spec: RunSpec
    subjects: list[str]  # names shown in results: the target, or the models
    pack_name: str
    fingerprint: str  # two runs with the same one asked exactly the same cases
    cases: int
    answers: int  # cases x repeats x subjects
    system_prompt: str | None = None
    judge: str | None = None  # the judge model's name
    providers: list[str] = Field(default_factory=list)  # behind the models and the judge
    created_at: datetime

    def refused_providers(self, allowed: Set[str]) -> list[str]:
        """Providers this run needs that may not see this workspace's data."""
        return sorted(set(self.providers) - allowed) if self.spec.holds_client_data else []


class Job(Frozen):
    """The work of a run, as the worker sees it."""

    id: str
    workspace_id: str
    user_id: str
    run_id: str
    state: JobState = JobState.QUEUED
    message: str = ""  # why it is paused or failed, in plain words
    resume_at: datetime | None = None
    total: int = 0
    done: int = 0
    errors: int = 0
    not_answered: int = 0  # the system under test was unavailable
    created_at: datetime
    started_at: datetime | None = None  # of the current stretch of work
    done_at_start: int = 0
    finished_at: datetime | None = None


class Progress(Frozen):
    """A job as shown to a client."""

    state: JobState
    message: str
    next_step: str
    total: int
    done: int
    errors: int
    not_answered: int
    resume_at: datetime | None = None
    estimated_finish: datetime | None = None


class RunView(Frozen):
    """A run with its progress."""

    run: Run
    progress: Progress


# ---------------------------------------------------------------- results


class Score(Frozen):
    """A pass rate and its margin of error."""

    passed: int
    decided: int
    failed: int
    errors: int
    skipped: int
    not_answered: int  # the system was unavailable; never part of the pass rate
    pass_rate: float | None  # None = no result yet
    low: float | None  # 95% Wilson interval
    high: float | None


class CategoryScore(Frozen):
    """How the checks of one category went. An answer counts once, with all its checks of it."""

    category: CheckCategory
    score: Score  # skipped = has a check, but nothing could decide it
    # what stopped the skipped ones: no AI grader in this run, or no steps from the system
    needs: list[Literal["ai_grader", "steps"]] = Field(default_factory=list)


class CheckScore(Frozen):
    """How one ready-made check went."""

    check: str
    name: str
    metric: str
    counts: bool
    score: Score  # skipped = not checked. All zero: no case has what it looks at
    not_checked: dict[str, int] = Field(default_factory=dict)  # why, and how often
    ai: bool = False


class SubjectScore(Frozen):
    """One target or model in a run."""

    subject: str
    overall: Score
    by: dict[str, dict[str, Score]]  # task, subsector, language, difficulty, behaviour
    latency_p50_ms: float | None = None
    categories: list[CategoryScore] = Field(default_factory=list)  # always all of them, in order
    # answers whose AI grader gave one verdict for several points, as in runs before categories
    not_split: int = 0
    ready: list[CheckScore] = Field(default_factory=list)  # the ready-made checks of the run


class Results(Frozen):
    """The outcome of a run so far."""

    run_id: str
    complete: bool
    release_label: str | None
    subjects: list[SubjectScore]


class GradeView(Frozen):
    """One check."""

    grader: str
    outcome: Verdict
    reason: str
    optional: bool = False  # never decides the verdict
    category: CheckCategory | None = None
    point: str = ""  # what the AI grader was asked
    ready: str = ""  # the id of the ready-made check it is
    name: str = ""  # and its name
    claims: list[ClaimResult] = Field(default_factory=list)  # what the AI grader said, and proved


class CaseView(Frozen):
    """One case and everything known about its answer."""

    case_id: str
    subject: str
    repeat: int
    verdict: Verdict
    question: str
    expected_answer: str = ""
    reference: str = ""
    quotes: list[str] = Field(default_factory=list)
    answer: str | None = None
    error: str | None = None
    grades: list[GradeView] = Field(default_factory=list)
    transcript: list[dict[str, str]] | None = None
    trace: dict[str, Any] | None = None
    tags: dict[str, str] = Field(default_factory=dict)
    categories: dict[CheckCategory, Verdict] = Field(default_factory=dict)


class Flip(Frozen):
    """A case whose verdict differs between two runs."""

    case_id: str
    before: Verdict
    after: Verdict


class RunComparison(Frozen):
    """Two runs, compared only on the cases both of them asked."""

    before: str
    after: str
    subject_before: str
    subject_after: str
    cases_compared: int
    cases_left_out: int  # only in one run, changed since, or without a verdict
    score_before: Score
    score_after: Score
    fixed: list[Flip]
    broken: list[Flip]
    p_value: float
    gap_is_real: bool
    in_words: str
    # the AI grader worked differently in the two runs, so a change can come from the grading
    graded_differently: bool = False
    # ready-made checks that count in the score of only one run, or with other settings
    counted_differently: list[str] = Field(default_factory=list)


class HistoryPoint(Frozen):
    """One finished run of a target or model."""

    run_id: str
    release_label: str | None
    created_at: datetime
    pack_name: str
    fingerprint: str  # only points with the same one can be compared directly
    counted: list[ChosenCheck] = Field(default_factory=list)  # and with the same of these
    score: Score


class SystemSummary(Frozen):
    """One system at a glance."""

    target: Target
    left_today: int
    runs: int
    open_run: RunView | None = None
    latest: HistoryPoint | None = None  # the last finished run
    previous: HistoryPoint | None = None  # the one before it on the same cases


class Overview(Frozen):
    """What the first page shows."""

    systems: list[SystemSummary]
    runs: list[RunView]  # newest first, a few
    client_packs: int


class PackUse(Frozen):
    """A set of cases a system was run on."""

    pack_name: str
    pack_id: str | None  # None = only Trellis cases, or the pack was deleted
    version: int | None
    cases: int
    runs: int
    last_run_id: str
    last_at: datetime


class Report(Frozen):
    """An exported report."""

    id: str
    workspace_id: str
    user_id: str
    run_id: str
    format: Literal["html", "json"]
    created_at: datetime


# ---------------------------------------------------------------- audit


class AuditEvent(Frozen):
    """Something a person or script did."""

    workspace_id: str
    user_id: str
    at: datetime
    actor: str
    action: str
    detail: dict[str, str] = Field(default_factory=dict)


class Deleted(Frozen):
    """What a deletion removed."""

    targets: int
    packs: int
    cases: int
    runs: int
    answers: int
    reports: int
