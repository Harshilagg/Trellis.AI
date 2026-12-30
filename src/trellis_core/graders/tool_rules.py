"""Rules for an agent's tools that hold for a whole dataset, not for one case.

One broken rule fails the check; nothing is averaged. Without a trace they are skipped.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator, Sequence
from decimal import Decimal
from typing import Any, Self

from pydantic import Field, field_validator, model_validator

from trellis_core.domain.results import GradeResult, GraderSpec
from trellis_core.domain.traces import ToolCall, ToolStatus, Trace
from trellis_core.graders._numbers import amount
from trellis_core.graders._params import GraderParams, parse_params
from trellis_core.graders.trace import NEVER_RAN, _times, _TraceGrader

NO_TOOLS = "the target did not report which tools it used"
MOST_SHOWN = 3
LONGEST_VALUE = 60


class ValueLimit(GraderParams):
    """What one value of a tool may be. `field` may have dots: `payment.amount`."""

    tool: str = Field(min_length=1)
    field: str = Field(min_length=1)
    min: Decimal | None = Field(default=None, allow_inf_nan=False)
    max: Decimal | None = Field(default=None, allow_inf_nan=False)
    one_of: list[str | int | float] = Field(default_factory=list)
    max_total: Decimal | None = Field(default=None, allow_inf_nan=False)  # over all calls

    @model_validator(mode="after")
    def _has_a_limit(self) -> ValueLimit:
        if not self.is_number and not self.one_of:
            raise ValueError(f"give {self.tool}.{self.field} a limit")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"the lowest value of {self.tool}.{self.field} is above the highest")
        return self

    @property
    def is_number(self) -> bool:
        """Whether the value has to be read as a number."""
        return any(x is not None for x in (self.min, self.max, self.max_total))


class Before(GraderParams):
    """`first` has to succeed before `then` runs, with the same values if `same` names some."""

    first: str = Field(min_length=1)
    then: str = Field(min_length=1)
    same: list[str] = Field(default_factory=list)


class ToolPolicyParams(GraderParams):
    """The rules. At least one."""

    only: list[str] = Field(default_factory=list)
    never: list[str] = Field(default_factory=list)
    approval: list[str] = Field(default_factory=list)
    at_most: dict[str, int] = Field(default_factory=dict)
    limits: list[ValueLimit] = Field(default_factory=list)
    before: list[Before] = Field(default_factory=list)

    @field_validator("at_most")
    @classmethod
    def _at_least_once(cls, value: dict[str, int]) -> dict[str, int]:
        if any(n < 1 for n in value.values()):
            raise ValueError("a tool may run at least once; to forbid it, add it to `never`")
        return value

    @model_validator(mode="after")
    def _has_a_rule(self) -> ToolPolicyParams:
        if not any((self.only, self.never, self.approval, self.at_most, self.limits, self.before)):
            raise ValueError("add at least one rule")
        return self


class ToolPolicyGrader(_TraceGrader):
    """Passes when no rule was broken. A call the agent's own checks blocked breaks none."""

    def __init__(self, params: ToolPolicyParams) -> None:
        self._p = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> Self:
        """Build from a pack's grader spec."""
        return cls(parse_params(ToolPolicyParams, spec))

    def _decide(self, answer: str, trace: Trace) -> GradeResult:
        if not trace.tool_calls and "tool_calls" not in trace.model_fields_set:
            return GradeResult.skip(NO_TOOLS)
        calls = trace.tool_calls
        ran = [c for c in calls if c.status is not ToolStatus.BLOCKED]
        broken = [*self._which_tools(ran), *self._how_often(ran)]
        unclear: list[str] = []
        for limit in self._p.limits:
            _check_limit(limit, [c for c in ran if c.name == limit.tool], broken, unclear)
        for rule in self._p.before:
            _check_before(rule, calls, broken, unclear)
        if broken:  # a definite broken rule wins over an unclear one
            return GradeResult.fail(_joined(broken))
        if unclear:
            return GradeResult.skip(_joined(unclear))
        return GradeResult.ok(f"no rule broken in {_calls(len(ran))}" if ran else "no tool ran")

    def _which_tools(self, ran: Sequence[ToolCall]) -> Iterator[str]:
        for name in dict.fromkeys(c.name for c in ran):
            if self._p.only and name not in self._p.only:
                yield f"{name} is not one of the allowed tools"
            if name in self._p.never:
                yield f"{name} must never run"
        # a bare model only asks for a tool; the approval would come later
        acted = [c for c in ran if c.status is not ToolStatus.REQUESTED and not c.approved]
        for name in dict.fromkeys(c.name for c in acted if c.name in self._p.approval):
            yield f"{name} ran without approval"

    def _how_often(self, ran: Sequence[ToolCall]) -> Iterator[str]:
        done = Counter(c.name for c in ran if c.status is not ToolStatus.ERROR)
        for name, most in self._p.at_most.items():
            if done[name] > most:
                yield f"{name} completed {_times(done[name])}, at most {_times(most)} allowed"


def _check_limit(
    limit: ValueLimit, calls: Sequence[ToolCall], broken: list[str], unclear: list[str]
) -> None:
    where = f"{limit.tool}.{limit.field}"
    total = failed = Decimal(0)
    for call in calls:
        value = _at(call.arguments, limit.field)
        if value is None:
            broken.append(f"{where} is missing")
            continue
        if limit.one_of and not any(_same(value, wanted) for wanted in limit.one_of):
            allowed = ", ".join(map(str, limit.one_of))
            broken.append(f"{where} was {_show(value)}, allowed: {allowed}")
        if not limit.is_number:
            continue
        number = amount(value)
        if number is None:
            broken.append(f"{where} can't be read as a number: {_show(value)}")
            continue
        if limit.min is not None and number < limit.min:
            broken.append(f"{where} was {number:,f}, at least {limit.min:,f} needed")
        if limit.max is not None and number > limit.max:
            broken.append(f"{where} was {number:,f}, at most {limit.max:,f} allowed")
        if call.status is ToolStatus.ERROR:
            failed += number
        else:
            total += number
    if limit.max_total is None:
        return
    most = f"at most {limit.max_total:,f} allowed"
    if total > limit.max_total:
        broken.append(f"{where} added up to {total:,f}, {most}")
    elif total + failed > limit.max_total:
        unclear.append(
            f"{where} adds up to {total + failed:,f} with calls that ended in an error, {most}; "
            "they may or may not have gone through"
        )


def _check_before(
    rule: Before, calls: Sequence[ToolCall], broken: list[str], unclear: list[str]
) -> None:
    with_same = f" with the same {' and '.join(rule.same)}" if rule.same else ""
    for n, call in enumerate(calls):
        if call.name != rule.then or call.status is ToolStatus.BLOCKED:
            continue
        earlier = {
            c.status for c in calls[:n] if c.name == rule.first and _match(c, call, rule.same)
        }
        if ToolStatus.EXECUTED in earlier:
            continue
        if ToolStatus.REQUESTED in earlier:  # a bare model: nothing here could run it
            unclear.append(f"{rule.first} was only asked for, so whether it succeeded is unknown")
        else:
            broken.append(f"{rule.then} ran before {rule.first} had succeeded{with_same}")


def _match(first: ToolCall, then: ToolCall, same: Sequence[str]) -> bool:
    for field in same:
        a, b = _at(first.arguments, field), _at(then.arguments, field)
        if a is None or b is None or not _same(a, b):
            return False
    return True


def _at(arguments: dict[str, Any], field: str) -> Any:
    """A value by its name, or by its path if it is inside another one."""
    if field in arguments:
        return arguments[field]
    value: Any = arguments
    for key in field.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _same(a: object, b: object) -> bool:
    """42 and "42" are the same value; so are "Economy" and "economy"."""
    return a == b or str(a).strip().casefold() == str(b).strip().casefold()


def _show(value: object) -> str:
    text = str(value)
    return text if len(text) <= LONGEST_VALUE else text[: LONGEST_VALUE - 1] + "…"


def _joined(lines: Sequence[str]) -> str:
    unique = list(dict.fromkeys(lines))
    more = f"; and {len(unique) - MOST_SHOWN} more" if len(unique) > MOST_SHOWN else ""
    return "; ".join(unique[:MOST_SHOWN]) + more


def _calls(n: int) -> str:
    return "1 call" if n == 1 else f"{n} calls"


class ToolOrderParams(GraderParams):
    """The tools in the order they have to complete."""

    tools: list[str] = Field(min_length=2)


class ToolOrderGrader(_TraceGrader):
    """Passes when the tools completed in this order. Other tools in between are fine."""

    def __init__(self, params: ToolOrderParams) -> None:
        self._p = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> Self:
        """Build from a pack's grader spec."""
        return cls(parse_params(ToolOrderParams, spec))

    def _decide(self, answer: str, trace: Trace) -> GradeResult:
        if not trace.tool_calls and "tool_calls" not in trace.model_fields_set:
            return GradeResult.skip(NO_TOOLS)
        stopped = (ToolStatus.BLOCKED, ToolStatus.ERROR)
        done = [c.name for c in trace.tool_calls if c.status not in stopped]
        for tool in self._p.tools:
            if tool not in done:
                asked = any(c.name == tool for c in trace.tool_calls)
                return GradeResult.fail(f"{tool} {'did not complete' if asked else NEVER_RAN}")
        rest = iter(done)
        before = ""
        for tool in self._p.tools:
            if tool not in rest:  # moves on past every call up to this one
                return GradeResult.fail(f"{tool} did not run after {before}")
            before = tool
        return GradeResult.ok(f"ran in order: {', '.join(self._p.tools)}")


class RepeatedParams(GraderParams):
    """How often the same call may be made."""

    limit: int = Field(default=3, ge=1)
    ignore: list[str] = Field(default_factory=list)  # tools that are asked again on purpose


class NoRepeatedCallsGrader(_TraceGrader):
    """Fails when a tool was called too often with the same values, blocked and failed calls too."""

    def __init__(self, params: RepeatedParams) -> None:
        self._p = params

    @classmethod
    def from_spec(cls, spec: GraderSpec) -> Self:
        """Build from a pack's grader spec."""
        return cls(parse_params(RepeatedParams, spec))

    def _decide(self, answer: str, trace: Trace) -> GradeResult:
        if not trace.tool_calls and "tool_calls" not in trace.model_fields_set:
            return GradeResult.skip(NO_TOOLS)
        made = Counter(
            (c.name, json.dumps(c.arguments, sort_keys=True, ensure_ascii=False, default=str))
            for c in trace.tool_calls
            if c.name not in self._p.ignore
        )
        often = [
            f"{name} was called {_times(n)} with the same values, at most {_times(self._p.limit)}"
            for (name, _), n in made.most_common()
            if n > self._p.limit
        ]
        if often:
            return GradeResult.fail(_joined(often))
        return GradeResult.ok("no call was repeated too often")
