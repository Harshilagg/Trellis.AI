"""Asks a model for claims with quotes. Whether a quote is real is checked by the grader."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ConfigDict, ValidationError

from trellis_core.config.logs import redact
from trellis_core.domain.claims import ClaimCheck, ClaimsRequest, Item, SaidCheck
from trellis_core.domain.enums import Role
from trellis_core.domain.errors import JudgeError, TargetError, TextTooLong
from trellis_core.domain.results import Message, TargetRequest
from trellis_core.judges.openai_judge import _bare, load_prompt
from trellis_core.ports.evaluation import ClaimsJudge, Target

logger = logging.getLogger(__name__)

CLAIMS_VERSION = "judge_claims_v1"
CORRECTION = (
    "\n\nYour previous reply was not valid. Reply with ONLY the JSON object, in exactly the shape "
    "described, with every check once."
)
# Groq's free tier counts the prompt and the whole output allowance (4,096) against 8,000 tokens a
# minute. A longer prompt would be refused, so it is not sent, and never cut without a word.
MOST_TOKENS = 3_800


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checks: list[SaidCheck]


def tokens_in(text: str) -> int:
    """A careful guess: Indian scripts take about one token a letter, English a quarter."""
    plain = sum(c.isascii() for c in text)
    return round(plain / 4 + (len(text) - plain) * 0.9)


def claims_prompt(checks: Sequence[ClaimCheck], version: str = CLAIMS_VERSION) -> str:
    """The instructions with only the checks that are asked, to spare tokens."""
    _credit, *parts = load_prompt(version).split("\n=== ")
    about = dict(part.split("\n", 1) for part in parts)
    return about["general"].replace("{checks}", "\n".join(about[c].strip() for c in checks))


def parse_claims(text: str, asked: Sequence[ClaimCheck]) -> dict[ClaimCheck, SaidCheck]:
    """The reply by check; ValueError unless every check was answered once."""
    try:
        said = _Reply.model_validate_json(_bare(text)).checks
    except ValidationError as exc:
        raise ValueError(str(exc)) from exc
    if sorted(s.check for s in said) != sorted(asked):
        raise ValueError("not every check was answered exactly once")
    return {s.check: s for s in said}


class OpenAIClaimsJudge:
    """Asks an OpenAI-compatible model through the Target port."""

    def __init__(
        self,
        llm: Target,
        max_attempts: int = 3,
        most_tokens: int = MOST_TOKENS,
        clean: Callable[[str], str] = redact,
    ) -> None:
        """clean: takes keys out of what is sent."""
        self._clean = clean
        self._llm = llm
        self._max_attempts = max(1, max_attempts)
        self._most_tokens = most_tokens

    async def ask(self, request: ClaimsRequest) -> dict[ClaimCheck, SaidCheck]:
        """One request for all checks; asked again if the reply is not valid."""
        items = [self._shown(i) for i in request.items]
        payload: dict[str, object] = {"items": items, "checks": [c.value for c in request.checks]}
        if request.role:
            payload["role"] = self._clean(request.role)
        system = claims_prompt(request.checks)
        user = json.dumps(payload, ensure_ascii=False)
        if tokens_in(system) + tokens_in(user) > self._most_tokens:
            raise TextTooLong("the texts are too long for the AI grader")
        for attempt in range(1, self._max_attempts + 1):
            # the bad reply is not sent back: it would cost tokens and teach nothing
            content = user if attempt == 1 else user + CORRECTION
            messages = [
                Message(role=Role.SYSTEM, content=system),
                Message(role=Role.USER, content=content),
            ]
            try:
                reply = await self._llm.send(
                    TargetRequest(case_id=f"judge:{request.case_id}", messages=messages)
                )
                return parse_claims(reply.text, request.checks)
            except TargetError as exc:
                raise JudgeError(f"judge model call failed: {exc}") from exc
            except ValueError:
                logger.info("bad claims for %s (attempt %d)", request.case_id, attempt)
        raise JudgeError(f"no valid claims after {self._max_attempts} attempts")

    def _shown(self, item: Item) -> dict[str, object]:
        if not item.sentences:
            return {"id": item.id, "text": self._clean(item.text)}
        sentences = [{"n": s.n, "text": self._clean(s.text)} for s in item.sentences]
        return {"id": item.id, "sentences": sentences}


class SharedClaimsJudge:
    """Lets the checks of one answer share a request: the same question is asked once at a time."""

    def __init__(self, inner: ClaimsJudge) -> None:
        self._inner = inner
        self._open: dict[str, asyncio.Task[dict[ClaimCheck, SaidCheck]]] = {}

    async def ask(self, request: ClaimsRequest) -> dict[ClaimCheck, SaidCheck]:
        """Join a request that is already on its way, or send it."""
        key = request.model_dump_json()
        task = self._open.get(key)
        if task is None:
            task = asyncio.ensure_future(self._inner.ask(request))
            self._open[key] = task
            task.add_done_callback(lambda _: self._open.pop(key, None))
        return await asyncio.shield(task)
