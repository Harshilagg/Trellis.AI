"""CaseExecutor: run one (case, target, repeat) end to end and produce a CaseResult."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from trellis_core.domain.enums import Role
from trellis_core.domain.errors import DailyCapReached, RunAbort, TargetError
from trellis_core.domain.results import (
    JUDGE_ERROR_PREFIX,
    SESSION_KEY,
    CaseResult,
    GradeResult,
    GraderOutcome,
    GraderSpec,
    Message,
    TargetRequest,
    TestCase,
    TokenUsage,
)
from trellis_core.domain.traces import Trace
from trellis_core.engine.conversation import Conversation, talk
from trellis_core.ports.evaluation import (
    Clock,
    ConversationGrader,
    CostEstimator,
    Grader,
    Target,
    TokenCounter,
    TraceGrader,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreparedCase:
    """A test case with its graders already built (so bad specs fail before the run)."""

    case: TestCase
    graders: Sequence[tuple[GraderSpec, Grader]]


class CaseExecutor:
    """Calls the target, measures latency/usage/cost, then applies every grader."""

    def __init__(self, tokens: TokenCounter, costs: CostEstimator, clock: Clock) -> None:
        self._tokens = tokens
        self._costs = costs
        self._clock = clock

    async def execute(
        self,
        prepared: PreparedCase,
        target: Target,
        repeat: int,
        system_prompt: str | None = None,
    ) -> CaseResult:
        """Return a CaseResult; target failures become error results, never exceptions."""
        case = prepared.case
        started_at = self._clock.now()
        start = self._clock.monotonic()
        base = {
            "case_id": case.id,
            "category": case.category,
            "target": target.name,
            "repeat": repeat,
            "started_at": started_at,
        }
        try:
            said = await talk(target, build_request(case, system_prompt), case.follow_ups)
        except TargetError as exc:
            latency = (self._clock.monotonic() - start) * 1000
            return CaseResult(
                **base, error=str(exc), unavailable=exc.unavailable, latency_ms=latency
            )
        latency = (self._clock.monotonic() - start) * 1000
        answer = said.answers[-1]
        usage = said.usage or self._estimate_usage(case, said)
        grades = await grade_answer(prepared, answer, said.trace, said.messages)
        return CaseResult(
            **base,
            answer=answer,
            latency_ms=latency,
            usage=usage,
            cost_usd=self._costs.estimate(target.name, usage),
            grades=grades,
            trace=said.trace,
            transcript=said.messages if case.follow_ups else None,
        )

    def _estimate_usage(self, case: TestCase, said: Conversation) -> TokenUsage:
        prompt = "\n".join([*(m.content for m in case.messages()), *case.follow_ups, *case.context])
        return TokenUsage(
            input_tokens=self._tokens.count(prompt),
            output_tokens=sum(self._tokens.count(a) for a in said.answers),
        )


def build_request(case: TestCase, system_prompt: str | None = None) -> TargetRequest:
    """The request a Target receives: the run's system prompt, then the case's own messages."""
    before = [Message(role=Role.SYSTEM, content=system_prompt)] if system_prompt else []
    metadata = {k: v for k, v in case.metadata.items() if isinstance(v, str)}
    metadata.setdefault(SESSION_KEY, uuid.uuid4().hex)  # new each time: no memory between cases
    return TargetRequest(
        case_id=case.id,
        messages=[*before, *case.messages()],
        context=case.context,
        tools=case.tools,
        metadata=metadata,
    )


async def grade_answer(
    prepared: PreparedCase,
    answer: str,
    trace: Trace | None = None,
    messages: Sequence[Message] = (),
) -> list[GraderOutcome]:
    """Apply every grader of a case to one answer (and its trace, if there is one)."""
    return list(
        await asyncio.gather(
            *(
                _safe_grade(s, grader, prepared.case, answer, trace, messages)
                for s, grader in prepared.graders
            )
        )
    )


async def finish_grades(prepared: PreparedCase, saved: CaseResult) -> list[GraderOutcome]:
    """Ask only the judge calls that failed; every grade already decided stays as it is."""
    said = saved.transcript or []
    waiting = [g.result.reason.startswith(JUDGE_ERROR_PREFIX) for g in saved.grades]
    if [g.grader for g in saved.grades] != [s.type for s, _ in prepared.graders]:
        return await grade_answer(prepared, saved.answer or "", saved.trace, said)
    todo = [pair for pair, wait in zip(prepared.graders, waiting, strict=True) if wait]
    fresh = iter(
        await grade_answer(PreparedCase(prepared.case, todo), saved.answer or "", saved.trace, said)
    )
    return [
        next(fresh) if wait else grade for grade, wait in zip(saved.grades, waiting, strict=True)
    ]


async def _safe_grade(
    spec: GraderSpec,
    grader: Grader,
    case: TestCase,
    answer: str,
    trace: Trace | None,
    messages: Sequence[Message],
) -> GraderOutcome:
    """A crashing grader is a bug in Trellis, not in the model: record it as skipped."""
    try:
        if isinstance(grader, ConversationGrader):
            result = await grader.grade_conversation(case, answer, trace, messages)
        elif trace is not None and isinstance(grader, TraceGrader):
            result = await grader.grade_trace(case, answer, trace)
        else:
            result = await grader.grade(case, answer)
    except (
        DailyCapReached
    ) as exc:  # the judge is used up or down today: keep the answer, judge it later
        result = GradeResult.skip(f"{JUDGE_ERROR_PREFIX}: {exc}")
    except RunAbort:
        raise  # daily cap / paid tier: stop the run, don't record a skipped grade
    except Exception as exc:  # robustness boundary: one bad grader must not kill a run
        logger.exception("grader %s crashed on case %s", spec.type, case.id)
        result = GradeResult.skip(f"grader crashed: {type(exc).__name__}")
    return GraderOutcome(grader=spec.type, result=result, optional=spec.optional, check=spec.check)
