"""Read a trace from a client's response, and pick the case metadata a client may see."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError

from trellis_core.domain.errors import TargetError
from trellis_core.domain.results import TargetRequest
from trellis_core.domain.traces import ModelCall, ToolCall, ToolStatus, Trace
from trellis_core.targets._json_path import extract

TRACE_KEY = "trellis_trace"


def find_trace(data: Any, path: str | None, target_name: str) -> Trace | None:
    """The trace at a path of the response, or None if there is none there."""
    if path is None:
        return None
    try:
        raw = extract(data, path)
    except TargetError:
        return None  # no trace: trace graders are skipped
    return parse_trace(raw, target_name)


def parse_trace(raw: Any, target_name: str) -> Trace | None:
    """A Trace from either format in docs/trace-format.md, or None if the response has none.

    A malformed one is an error, not a pass.
    """
    if raw is None:
        return None
    try:
        if isinstance(raw, list):
            return _from_steps(raw)
        if isinstance(raw, Mapping) and "steps" in raw:
            extra = {k: v for k, v in raw.items() if k != "steps"}
            return Trace.model_validate(
                {**_from_steps(raw["steps"]).model_dump(exclude_unset=True), **extra}
            )
        return Trace.model_validate(raw)
    except ValidationError as exc:
        where = ".".join(map(str, exc.errors()[0]["loc"]))
        raise TargetError(f"{target_name}: invalid trace at {where or 'top level'}") from exc
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise TargetError(f"{target_name}: invalid trace: {exc}") from exc


def _from_steps(steps: Any) -> Trace:
    models: list[ModelCall] = []
    calls: list[dict[str, Any]] = []
    retrieved: list[str] | None = None  # None = no step says what was retrieved
    for number, step in enumerate(steps, start=1):
        kind = step.get("type") if isinstance(step, Mapping) else None
        if kind == "model_call":
            models.append(
                ModelCall(
                    model=str(step.get("model") or "unknown"), output=str(step.get("output") or "")
                )
            )
        elif kind == "tool_call":
            wanted = {k: step[k] for k in ("status", "approved", "reason") if k in step}
            calls.append(
                {
                    "id": step.get("id"),
                    "open": True,
                    "name": step["name"],
                    "arguments": step.get("arguments") or {},
                    **wanted,
                }
            )
        elif kind == "tool_result":
            _attach(calls, step, number)
        elif kind == "retrieved":
            retrieved = (retrieved or []) + [_passage(p) for p in step.get("passages") or []]
        else:
            raise ValueError(f"step {number} has unknown type {kind!r}")
    done = [{k: v for k, v in c.items() if k not in ("id", "open")} for c in calls]
    return Trace(
        model_calls=models,
        tool_calls=[ToolCall.model_validate(c) for c in done],
        **({} if retrieved is None else {"retrieved": retrieved}),
    )


def _attach(calls: list[dict[str, Any]], step: Mapping[str, Any], number: int) -> None:
    """Give a result to the call with the same id, or else the oldest open one of that name."""
    for call in calls:
        same = call["id"] == step["id"] if step.get("id") else call["name"] == step.get("name")
        if call["open"] and same:
            call["open"] = False
            call["result"] = step.get("result")
            if step.get("error"):
                call.update(status=ToolStatus.ERROR, reason=str(step["error"]))
            return
    raise ValueError(f"step {number} is a result without a call")


def _passage(passage: Any) -> str:
    if not isinstance(passage, Mapping):
        return str(passage)
    return ": ".join(str(passage[k]) for k in ("id", "text") if passage.get(k))


def requested_tools(message: Mapping[str, Any], model: str) -> Trace | None:
    """Tool calls in an OpenAI-style message, also when it has text. Nothing ran them."""
    calls = []
    for item in message.get("tool_calls") or []:
        function = item.get("function") or {}
        raw = function.get("arguments") or "{}"
        try:
            arguments = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            arguments = None
        if not isinstance(arguments, dict):
            arguments = {"invalid_json": raw}
        name = str(function.get("name") or "unknown")
        calls.append(ToolCall(name=name, arguments=arguments, status=ToolStatus.REQUESTED))
    if not calls:
        return None
    asked = ModelCall(
        model=model,
        output=str(message.get("content") or ""),
        requested_tools=[c.name for c in calls],
    )
    return Trace(model_calls=[asked], tool_calls=calls)


def chosen_metadata(request: TargetRequest, keys: Sequence[str]) -> dict[str, str]:
    """Only the keys named in config: case metadata may hold the expected answer."""
    metadata = request.metadata or {}
    return {key: metadata[key] for key in keys if key in metadata}
