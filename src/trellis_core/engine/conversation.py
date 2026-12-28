"""ConversationRunner: talk to a target over several turns and keep the whole evidence."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field

from trellis_core.domain.enums import Role
from trellis_core.domain.results import Message, TargetRequest
from trellis_core.domain.traces import Trace, merge_traces
from trellis_core.ports.evaluation import Target

SESSION_KEY = "session_id"

NextTurn = Callable[[Sequence[Message]], Awaitable[str | None]]
"""Given the conversation so far, the next user message, or None to stop."""


@dataclass(frozen=True)
class Conversation:
    """Every message, and one merged trace (None if the target reports no traces)."""

    messages: list[Message] = field(default_factory=list)
    trace: Trace | None = None

    @property
    def answers(self) -> list[str]:
        """What the target said, in order."""
        return [m.content for m in self.messages if m.role is Role.ASSISTANT]


def scripted(turns: Sequence[str]) -> NextTurn:
    """Say these lines in order, whatever the target answers."""
    left = iter(turns)

    async def next_turn(_: Sequence[Message]) -> str | None:
        return next(left, None)

    return next_turn


class ConversationRunner:
    """Sends the growing conversation each turn, as a chat client does."""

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
        for _ in range(self._max_turns):
            text = await next_turn(messages)
            if text is None:
                break
            messages.append(Message(role=Role.USER, content=text))
            response = await target.send(
                TargetRequest(
                    case_id=session_id,
                    messages=list(messages),
                    metadata={**(metadata or {}), SESSION_KEY: session_id},
                )
            )
            messages.append(Message(role=Role.ASSISTANT, content=response.text))
            if response.trace is not None:
                traces.append(response.trace)
        return Conversation(messages=messages, trace=merge_traces(traces))
