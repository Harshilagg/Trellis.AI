"""What a system was given to answer from: passages, tool results and the user's own words."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from trellis_core.domain.results import TestCase
from trellis_core.domain.traces import ToolStatus, Trace

FEWEST_WORDS = 4  # a passage with fewer is taken for the name of one, such as "refunds#2"


def passages_of(case: TestCase, trace: Trace | None) -> list[str]:
    """The text the case brings along, and what the system found."""
    reference = str(case.metadata.get("reference") or "")
    found = trace.retrieved if trace else []
    return [*case.context, *([reference] if reference else []), *found]


def said_by_user(case: TestCase) -> str:
    """Everything the user says in the case."""
    return "\n".join([case.input_text(), *case.follow_ups])


def is_only_a_name(passage: str) -> bool:
    """Whether a system shared just the name of a passage, not its text."""
    return len(passage.split()) < FEWEST_WORDS


def results_of(trace: Trace) -> list[str]:
    """What each tool said, as text. An error's own words count too."""
    texts = []
    for call in trace.tool_calls:
        if call.result is not None:
            texts.append("\n".join(_lines(call.result)))
        if call.reason:
            texts.append(call.reason)
    return texts


def has_hidden_result(trace: Trace) -> bool:
    """Whether a tool ran and the system did not share what it returned."""
    return any(
        c.status is ToolStatus.EXECUTED and "result" not in c.model_fields_set
        for c in trace.tool_calls
    )


def _lines(value: Any, name: str = "") -> Iterator[str]:
    """Each value of a result on its own line, so that two numbers are never read as one."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from _lines(inner, str(key))
    elif isinstance(value, list):
        for inner in value:
            yield from _lines(inner, name)
    else:
        yield str(value)
        if isinstance(value, int | float) and any(w in name.lower() for w in ("percent", "pct")):
            yield f"{value}%"  # {"fee_percent": 10} says 10%
