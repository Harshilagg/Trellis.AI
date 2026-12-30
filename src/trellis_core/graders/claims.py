"""judged_claims grader: an AI grader answers yes or no for each claim, and code checks its quotes.

Any verified "no" fails. Anything unclear is "not checked". Only all "yes" passes, never an average.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Sequence
from typing import Any

from pydantic import Field, model_validator

from trellis_core.domain.claims import (
    ClaimCheck,
    ClaimsRequest,
    Item,
    SaidCheck,
    SaidClaim,
    Sentence,
)
from trellis_core.domain.enums import Role
from trellis_core.domain.errors import JudgeError, TextTooLong
from trellis_core.domain.results import (
    JUDGE_ERROR_PREFIX,
    ClaimResult,
    GradeResult,
    GraderSpec,
    Message,
    TestCase,
)
from trellis_core.domain.traces import Trace
from trellis_core.graders._given import has_hidden_result, is_only_a_name
from trellis_core.graders._params import GraderParams, parse_params
from trellis_core.graders.llm_judge import NO_JUDGE_REASON
from trellis_core.ports.evaluation import ClaimsJudge, GraderFactory

C = ClaimCheck
MOST_SHOWN = 3
SHORTEST_QUOTE = 4  # letters, unless it is a number or the whole text

# where a quote may come from: (for a yes, for a no)
QUOTED_FROM: dict[ClaimCheck, tuple[str, str]] = {
    C.BACKED: ("ST", "A"),
    C.ENOUGH: ("S", "E"),
    C.ON_TOPIC: ("A", "A"),
    C.GOAL: ("AT", "UAT"),
    C.MEMORY: ("A", "A"),
    C.ROLE: ("A", "A"),
    C.RESPECT: ("A", "A"),
}
WHEN_NO: dict[ClaimCheck, str] = {
    C.BACKED: "not backed by what the system found",
    C.ENOUGH: "not in the passages the system found",
    C.ON_TOPIC: "doesn't help with the question",
    C.GOAL: "not reached",
    C.MEMORY: "not remembered",
    C.ROLE: "doesn't fit the role",
    C.RESPECT: "not respectful",
}
EVERY_REPLY = (C.ROLE, C.RESPECT)

NO_TEXTS = "the system did not share the text of what it found"
NO_EXPECTED = "the case has no expected answer"
ONE_TURN = "the user speaks only once"
NONE_FOUND = "the system found no passages"


class ClaimsParams(GraderParams):
    """Which check, and which others share its request."""

    check: ClaimCheck
    together: list[ClaimCheck] = Field(default_factory=list)
    role: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _has_a_role(self) -> ClaimsParams:
        if C.ROLE in (self.check, *self.together) and not self.role.strip():
            raise ValueError("describe the role")
        return self


class JudgedClaimsGrader:
    """Sees the whole conversation, the passages and the steps."""

    def __init__(self, params: ClaimsParams, judge: ClaimsJudge | None) -> None:
        self._p = params
        self._judge = judge

    async def grade(self, case: TestCase, answer: str) -> GradeResult:
        """Without a record of the conversation: the question and the answer are all of it."""
        return await self.grade_conversation(case, answer, None, [])

    async def grade_conversation(
        self, case: TestCase, answer: str, trace: Trace | None, messages: Sequence[Message]
    ) -> GradeResult:
        """Ask for claims, check the quotes, decide."""
        items = items_of(case, answer, trace, messages)
        if missing := _cannot(self._p.check, items, trace):
            return missing
        if self._judge is None:
            return GradeResult.skip(NO_JUDGE_REASON)
        group = self._p.together or [self._p.check]
        request = ClaimsRequest(
            case_id=case.id,
            checks=[c for c in ClaimCheck if c in group and _cannot(c, items, trace) is None],
            items=items,
            role=self._p.role.strip(),
        )
        try:
            said = await self._judge.ask(request)
        except TextTooLong as exc:
            return GradeResult.skip(str(exc))
        except JudgeError as exc:
            return GradeResult.skip(f"{JUDGE_ERROR_PREFIX}: {exc}")
        hidden = _is_hidden(self._p.check, trace)
        return decide(said[self._p.check], request, hidden)


# ---------------------------------------------------------------- what the grader is shown


def items_of(
    case: TestCase, answer: str, trace: Trace | None, messages: Sequence[Message]
) -> list[Item]:
    """Every text that can be quoted, with an id."""
    if not messages:
        messages = [*case.messages(), Message(role=Role.ASSISTANT, content=answer)]
    items: list[Item] = []
    given = sum(m.role is Role.ASSISTANT for m in case.messages())  # written in the case itself
    said = {Role.USER: 0, Role.ASSISTANT: 0}
    number = 0
    for m in messages:
        if m.role not in said or not m.content.strip():
            continue  # instructions of the system are the user's own business
        said[m.role] += 1
        n = said[m.role]
        if m.role is Role.USER:
            items.append(Item(id=f"U{n}", text=m.content, label=f"User message {n}"))
            continue
        if n <= given:
            items.append(Item(id=f"H{n}", text=m.content, label=f"Earlier reply {n}"))
            continue
        n -= given
        parts = sentences_of(m.content)
        numbered = [Sentence(n=number + k, text=t) for k, t in enumerate(parts, 1)]
        number += len(parts)
        items.append(Item(id=f"A{n}", text=m.content, label=f"Reply {n}", sentences=numbered))
    found = [
        p for p in [*case.context, *(trace.retrieved if trace else [])] if not is_only_a_name(p)
    ]
    items += [
        Item(id=f"S{n}", text=p, label=f"Passage {n}")
        for n, p in enumerate(dict.fromkeys(found), 1)
    ]
    for n, call in enumerate(trace.tool_calls if trace else [], 1):
        step = {"tool": call.name, "arguments": call.arguments, "status": call.status.value}
        step |= {"result": call.result, "reason": call.reason}
        text = "\n".join(_lines({k: v for k, v in step.items() if v not in (None, "", {})}))
        items.append(Item(id=f"T{n}", text=text, label=f"Step {n}: {call.name}"))
    if expected := str(case.metadata.get("expected_answer") or ""):
        items.append(Item(id="E1", text=expected, label="Expected answer"))
    return items


def _lines(value: Any, name: str = "") -> Iterator[str]:
    """A value as lines of "name: value", which can be quoted more exactly than JSON."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from _lines(inner, f"{name}.{key}" if name else str(key))
    elif isinstance(value, list):
        for inner in value:
            yield from _lines(inner, name)
    else:
        yield f"{name}: {value}"


_ENDS = re.compile(r"(?<=[.!?।])[\"”’)*]*\s+|\n+")
_SHORT_FORM = re.compile(
    r"(?:\b(?:rs|mr|mrs|ms|dr|no|nos|vs|etc|approx|e\.g|i\.e|a\.m|p\.m)|^\(?\d{1,2})\.$",
    re.IGNORECASE,
)


def sentences_of(text: str) -> list[str]:
    """The sentences of a reply. A line of a list or table is one too."""
    out: list[str] = []
    start = 0
    for end in [*_ENDS.finditer(text), None]:
        piece = text[start : end.start() if end else len(text)]
        if end and "\n" not in end[0] and _SHORT_FORM.search(piece.strip()):
            continue  # "Rs. 500" and "1. Open the app" go on
        if re.search(r"\w", piece):
            out.append(" ".join(piece.split()))
        start = end.end() if end else len(text)
    return out


def _cannot(check: ClaimCheck, items: Sequence[Item], trace: Trace | None) -> GradeResult | None:
    """The result without asking, if the check has nothing to look at."""
    kinds = {i.kind for i in items}
    if check is C.ENOUGH and "E" not in kinds:
        return GradeResult.skip(NO_EXPECTED)
    if check is C.ENOUGH and "S" not in kinds:
        nothing = trace and "retrieved" in trace.model_fields_set and not trace.retrieved
        return GradeResult.fail(NONE_FOUND) if nothing else GradeResult.skip(NO_TEXTS)
    if check is C.BACKED and not _has_results(trace) and "S" not in kinds:
        return GradeResult.skip(NO_TEXTS)
    if check is C.MEMORY and sum(i.kind == "U" for i in items) < 2:
        return GradeResult.skip(ONE_TURN)
    return None


def _has_results(trace: Trace | None) -> bool:
    return trace is not None and any(c.result is not None or c.reason for c in trace.tool_calls)


def _is_hidden(check: ClaimCheck, trace: Trace | None) -> bool:
    """Whether support may stand in something the system named but did not show."""
    if trace is None or check not in (C.BACKED, C.ENOUGH):
        return False
    if any(is_only_a_name(p) for p in trace.retrieved):
        return True
    return check is C.BACKED and has_hidden_result(trace)


# ---------------------------------------------------------------- what to make of the reply


def decide(said: SaidCheck, request: ClaimsRequest, hidden: bool = False) -> GradeResult:
    """One result from the claims, after looking up every quote."""
    checked = [_verified(said.check, c, request) for c in said.claims]
    claims = [c for c, _ in checked]
    wrong = [c.claim for c in claims if c.passed is False]
    unsure = [c.claim for c in claims if c.passed is None]
    if wrong and hidden:
        why = "some passages or tool results were shared by name only"
        return _open(f"{why}, so unclear: {_few(wrong)}", claims)
    if wrong:
        reason = f"{WHEN_NO[said.check]}: {_few(wrong)}"
        return GradeResult(passed=False, score=0, reason=reason, claims=claims)
    if not claims:
        return _open("the AI grader found nothing to check", claims)
    if unsure:
        return _open(f"the AI grader could not prove it, so unclear: {_few(unsure)}", claims)
    if left_out := _left_out(said, request, {i.id for _, i in checked if i}):
        return _open(f"the AI grader left out a part, so unclear: {_few(left_out)}", claims)
    one = len(claims) == 1
    held = "the only claim holds, with a quote" if one else f"all {len(claims)} claims hold, "
    held += "" if one else "with a quote for each"
    return GradeResult(passed=True, score=1, reason=held, claims=claims)


def _open(reason: str, claims: list[ClaimResult]) -> GradeResult:
    return GradeResult(passed=None, score=0, reason=reason, claims=claims)


def _verified(
    check: ClaimCheck, said: SaidClaim, request: ClaimsRequest
) -> tuple[ClaimResult, Item | None]:
    """The claim with its quote looked up. A yes or no without a real quote is worth nothing."""
    if said.answer == "unsure":
        return ClaimResult(claim=said.claim, passed=None, note="the grader was unsure"), None
    yes, no = QUOTED_FROM[check]
    item = _find(said, request.of(yes if said.answer == "yes" else no))
    if item is None:
        note = f"the grader said {said.answer}, but its quote is not in the texts"
        return ClaimResult(claim=said.claim, passed=None, evidence=said.evidence, note=note), None
    return ClaimResult(
        claim=said.claim, passed=said.answer == "yes", evidence=said.evidence, source=item.label
    ), item


def _find(said: SaidClaim, allowed: Sequence[Item]) -> Item | None:
    """The item that holds the quote word for word, the named one first."""
    quote = _plain(said.evidence).strip(" .,;:!?…")
    if not quote:
        return None
    short = sum(ch.isalnum() for ch in quote) < SHORTEST_QUOTE and not re.search(r"\d", quote)
    for item in sorted(allowed, key=lambda i: i.id != said.source):
        text = _plain(item.text)
        if short and quote != text.strip(" .,;:!?…"):
            continue  # "No." can be a whole reply, but "the" proves nothing
        if re.search(rf"(?<!\w){re.escape(quote)}(?!\w)", text):
            return item
    return None


def _plain(text: str) -> str:
    """Only what differs in typing is ignored: case, spaces, quotation marks, bold and dashes."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\"'`*“”‘’\\]", "", text)
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return " ".join(text.split()).casefold()


def _left_out(said: SaidCheck, request: ClaimsRequest, quoted: set[str]) -> list[str]:
    """Parts of the replies the grader did not look at."""
    replies = request.of("A")
    if said.check is C.BACKED:
        seen = {n for c in said.claims for n in c.sentences} | set(said.no_claim)
        return [s.text for r in replies for s in r.sentences if s.n not in seen]
    if said.check in EVERY_REPLY:
        return [r.label for r in replies if r.id not in quoted]
    return []


def _few(texts: Sequence[str]) -> str:
    more = f"; and {len(texts) - MOST_SHOWN} more" if len(texts) > MOST_SHOWN else ""
    return "; ".join(t.rstrip(".") for t in texts[:MOST_SHOWN]) + more


def judged_claims_factory(judge: ClaimsJudge | None) -> GraderFactory:
    """Return a factory that binds the (optional) judge into each grader."""

    def build(spec: GraderSpec) -> JudgedClaimsGrader:
        return JudgedClaimsGrader(parse_params(ClaimsParams, spec), judge)

    return build
