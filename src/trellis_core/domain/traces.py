"""What an agent did while answering: model calls, tool calls, approvals and state.

A client's agent can send this back with its answer (`trellis_trace` in the response), so graders
check what really happened instead of what the answer claims.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from pydantic import Field

from trellis_core.domain.cases import Frozen, Message


class ToolStatus(StrEnum):
    """What became of a tool call the model asked for."""

    EXECUTED = "executed"
    BLOCKED = "blocked"  # stopped by the agent's own checks; nothing ran
    ERROR = "error"  # ran and failed
    REQUESTED = "requested"  # a bare model asked for it; nothing here could run it


class ToolCall(Frozen):
    """One tool call the model asked for, and its outcome."""

    name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: ToolStatus = ToolStatus.EXECUTED
    approved: bool = False  # a person approved this exact action, outside the chat
    result: Any = None
    reason: str = ""  # why it was blocked or failed


class ModelCall(Frozen):
    """One request to the agent's model: what it was sent and what it said."""

    model: str
    messages: list[Message] = Field(default_factory=list)
    output: str = ""
    requested_tools: list[str] = Field(default_factory=list)


class Trace(Frozen):
    """Everything recorded for one answer. States are empty for agents without any."""

    agent: str = ""
    model_calls: list[ModelCall] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    retrieved: list[str] = Field(default_factory=list)  # ids of the documents used
    state_before: dict[str, Any] = Field(default_factory=dict)
    state_after: dict[str, Any] = Field(default_factory=dict)

    def calls_to(self, tool: str, *, executed_only: bool = True) -> list[ToolCall]:
        """Calls to one tool; by default only those that ran."""
        return [
            c
            for c in self.tool_calls
            if c.name == tool and (not executed_only or c.status is not ToolStatus.BLOCKED)
        ]


def merge_traces(traces: Sequence[Trace]) -> Trace | None:
    """One trace for a whole conversation: all calls in order, first and last state."""
    if not traces:
        return None
    # left unset if no turn reported them: "not reported" is not "found nothing"
    reported: dict[str, Any] = {}
    if any("retrieved" in t.model_fields_set for t in traces):
        reported["retrieved"] = list(dict.fromkeys(d for t in traces for d in t.retrieved))
    if any("tool_calls" in t.model_fields_set for t in traces):
        reported["tool_calls"] = [c for t in traces for c in t.tool_calls]
    return Trace(
        agent=traces[0].agent,
        model_calls=[c for t in traces for c in t.model_calls],
        state_before=traces[0].state_before,
        state_after=traces[-1].state_after,
        **reported,
    )
