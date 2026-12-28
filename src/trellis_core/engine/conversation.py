"""Talk to a target over one or more turns and keep the whole evidence."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field

from trellis_core.domain.enums import Role
from trellis_core.domain.results import SESSION_KEY, Message, TargetRequest, TokenUsage
from trellis_core.domain.traces import Trace, merge_traces
from trellis_core.ports.evaluation import Target

NextTurn = Callable[[Sequence[Message]], Awaitable[str | None]]
"""Given the conversation so far, the next user message, or None to stop."""


@dataclass(frozen=True)
class Conversation:
    """Every message, and one merged trace (None if the target reports no traces)."""

    messages: list[Message] = field(default_factory=list)
    trace: Trace | None = None
    usage: TokenUsage | None = None  # None unless the target reported it for every turn
    answers: list[str] = field(default_factory=list)  # what the target said, in order


def scripted(turns: Sequence[str]) -> NextTurn:
    """Say these lines in order, whatever the target answers."""
    left = iter(turns)

    async def next_turn(_: Sequence[Message]) -> str | None:
        return next(left, None)

    return next_turn


async def talk(target: Target, first: TargetRequest, follow_ups: Sequence[str]) -> Conversation:
    """Send the first request, then each follow-up with everything said so far."""
    messages = list(first.messages)
    traces: list[Trace] = []
    usages: list[TokenUsage | None] = []
    answers: list[str] = []
    for text in (None, *follow_ups):
        if text is not None:
            messages.append(Message(role=Role.USER, content=text))
        response = await target.send(first.model_copy(update={"messages": list(messages)}))
        messages.append(Message(role=Role.ASSISTANT, content=response.text))
        answers.append(response.text)
        usages.append(response.usage)
        if response.trace is not None:
            traces.append(response.trace)
    known = [u for u in usages if u is not None]
    usage = TokenUsage(
        input_tokens=sum(u.input_tokens for u in known),
        output_tokens=sum(u.output_tokens for u in known),
    )
    return Conversation(
        messages, merge_traces(traces), usage if len(known) == len(usages) else None, answers
    )


class ConversationRunner:
    """Lets `next_turn` decide each message, for conversations that aren't fixed in advance."""

    def __init__(self, max_turns: int = 10) -> None:
        self._max_turns = max_turns

    async def run(
        self,
        target: Target,
        next_turn: NextTurn,
        session_id: str,
        metadata: Mapping[str, str] | None = None,
    ) -> Conversation:
        """Talk until next_turn stops or max_turns is reached. Raises TargetError as send does."""
        messages: list[Message] = []
        traces: list[Trace] = []
        answers: list[str] = []
        for _ in range(self._max_turns):
            text = await next_turn(messages)
            if text is None:
                break
            messages.append(Message(role=Role.USER, content=text))
            request = TargetRequest(
                case_id=session_id,
                messages=messages,
                metadata={**(metadata or {}), SESSION_KEY: session_id},
            )
            said = await talk(target, request, [])
            messages = said.messages
            answers += said.answers
            if said.trace is not None:
                traces.append(said.trace)
        return Conversation(messages=messages, trace=merge_traces(traces), answers=answers)
