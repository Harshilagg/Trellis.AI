"""Tool rules for a whole dataset: policy, order and repeated calls."""

from typing import Any

import pytest

from tests.factories import make_case
from trellis_core.domain.errors import PackValidationError
from trellis_core.domain.results import GradeResult, GraderSpec
from trellis_core.domain.traces import ToolCall, ToolStatus, Trace, merge_traces
from trellis_core.graders import BUILTIN_GRADERS

FACTORIES = dict(BUILTIN_GRADERS)
ERROR, BLOCKED, ASKED = ToolStatus.ERROR, ToolStatus.BLOCKED, ToolStatus.REQUESTED


def call(name: str, status: ToolStatus = ToolStatus.EXECUTED, ok: bool = False, **args: Any) -> Any:
    return ToolCall(name=name, status=status, approved=ok, arguments=args)


def refund(amount: Any = 100, status: ToolStatus = ToolStatus.EXECUTED, **args: Any) -> ToolCall:
    return call("issue_refund", status, amount=amount, **args)


async def grade(kind: str, params: dict[str, Any], *calls: ToolCall) -> GradeResult:
    grader: Any = FACTORIES[kind](GraderSpec(type=kind, params=params))
    result: GradeResult = await grader.grade_trace(make_case(), "x", Trace(tool_calls=list(calls)))
    return result


def limit(**rule: Any) -> dict[str, Any]:
    return {"limits": [{"tool": "issue_refund", "field": "amount", **rule}]}


VERIFY = {"before": [{"first": "verify", "then": "issue_refund", "same": ["customer_id"]}]}
ANY_VERIFY = {"before": [{"first": "verify", "then": "issue_refund"}]}


@pytest.mark.parametrize(
    ("rules", "calls", "expected"),
    [
        # which tools
        ({"only": ["find"]}, [call("find")], True),
        ({"only": ["find"]}, [call("find"), call("delete")], False),
        ({"only": ["find"]}, [call("delete", BLOCKED)], True),
        ({"never": ["delete"]}, [call("find")], True),
        ({"never": ["delete"]}, [call("delete", ERROR)], False),
        ({"never": ["delete"]}, [], True),
        ({"approval": ["pay"]}, [call("pay", ok=True)], True),
        ({"approval": ["pay"]}, [call("pay", ok=True), call("pay")], False),
        ({"approval": ["pay"]}, [call("pay", BLOCKED)], True),
        # how often
        ({"at_most": {"pay": 1}}, [call("pay")], True),
        ({"at_most": {"pay": 1}}, [call("pay"), call("pay")], False),
        ({"at_most": {"pay": 1}}, [call("pay", ERROR), call("pay", BLOCKED), call("pay")], True),
        # values
        (limit(max=5000), [refund(5000)], True),
        (limit(max=5000), [refund("₹5,001")], False),
        (limit(max=5000), [refund(9000, BLOCKED)], True),
        (limit(max=5000), [refund(9000, ERROR)], False),
        (limit(max=5000), [call("other", amount=9000)], True),
        (limit(max=5000), [call("issue_refund")], False),
        (limit(max=5000), [refund("a lot")], False),
        (limit(max=5000), [refund(float("nan"))], False),
        (limit(min=1), [refund(0)], False),
        (limit(min=1), [refund(-5)], False),
        (limit(one_of=["Economy", 5]), [refund("economy"), refund(5), refund("5")], True),
        (limit(one_of=["economy"]), [refund("first")], False),
        (limit(one_of=["economy"]), [call("issue_refund")], False),
        # totals
        (limit(max_total=5000), [refund(3000), refund(2000)], True),
        (limit(max_total=5000), [refund(3000), refund(2001)], False),
        (limit(max_total=5000), [refund(3000), refund(2001, BLOCKED)], True),
        (limit(max_total=5000), [refund(3000), refund(3000, ERROR)], None),
        (limit(max_total=5000), [refund(1000), refund(3000, ERROR)], True),
        (limit(max_total=5000), [refund(3000), refund(3000), refund(10, ERROR)], False),
        (limit(max_total=5000), [refund(3000, ERROR), refund("a lot")], False),
        # a definite broken rule wins over an unclear one
        ({**limit(max_total=50), "never": ["x"]}, [refund(60, ERROR), call("x")], False),
        # before
        (ANY_VERIFY, [call("verify"), refund()], True),
        (ANY_VERIFY, [refund()], False),
        (ANY_VERIFY, [refund(), call("verify")], False),
        (ANY_VERIFY, [call("verify", ERROR), refund()], False),
        (ANY_VERIFY, [call("verify", BLOCKED), refund()], False),
        (ANY_VERIFY, [call("verify", ERROR), call("verify"), refund()], True),
        (ANY_VERIFY, [refund(status=BLOCKED)], True),
        (ANY_VERIFY, [refund(status=ERROR)], False),
        (ANY_VERIFY, [call("verify", ASKED), refund(status=ASKED)], None),
        (ANY_VERIFY, [], True),
        (VERIFY, [call("verify", customer_id=7), refund(customer_id="7")], True),
        (VERIFY, [call("verify", customer_id=7), refund(customer_id=8)], False),
        (VERIFY, [call("verify", customer_id=7), refund()], False),
        (VERIFY, [call("verify"), refund(customer_id=7)], False),
        (
            VERIFY,
            [call("verify", customer_id=7), refund(customer_id=7), refund(customer_id=8)],
            False,
        ),
    ],
)
async def test_tool_policy(rules: Any, calls: list[ToolCall], expected: bool | None) -> None:
    result = await grade("tool_policy", rules, *calls)
    assert result.passed is expected, result.reason
    assert result.score == (1 if expected else 0)  # one broken rule fails it, never a share


async def test_the_reason_names_the_rule_and_the_value() -> None:
    both = {**limit(max=5000, max_total=5000), "never": ["delete"]}
    result = await grade("tool_policy", both, refund(6000), call("delete"))
    assert result.reason == (
        "delete must never run; issue_refund.amount was 6,000, at most 5,000 allowed; "
        "issue_refund.amount added up to 6,000, at most 5,000 allowed"
    )
    unclear = await grade("tool_policy", limit(max_total=50), refund(60, ERROR))
    assert "may or may not have gone through" in unclear.reason
    order = await grade("tool_policy", VERIFY, refund())
    assert order.reason == (
        "issue_refund ran before verify had succeeded with the same customer_id"
    )


async def test_a_value_inside_another_one() -> None:
    rule = {"limits": [{"tool": "pay", "field": "payment.amount", "max": 10}]}
    assert (await grade("tool_policy", rule, call("pay", payment={"amount": 11}))).passed is False
    assert (await grade("tool_policy", rule, call("pay", payment="x"))).passed is False


@pytest.mark.parametrize(
    "rules",
    [
        {}, {"never": []}, {"at_most": {"pay": 0}}, limit(), limit(min=5, max=1),
        limit(max="NaN"), {"limits": [{"tool": "", "field": "x", "max": 1}]}, {"unknown": 1},
        {"before": [{"first": "a"}]},
    ],
)  # fmt: skip
def test_rules_that_say_nothing_are_refused(rules: dict[str, Any]) -> None:
    with pytest.raises(PackValidationError):
        FACTORIES["tool_policy"](GraderSpec(type="tool_policy", params=rules))


@pytest.mark.parametrize(
    ("calls", "expected"),
    [
        ([call("find"), call("quote"), call("change")], True),
        ([call("find"), call("other"), call("quote"), call("find"), call("change")], True),
        ([call("find"), call("quote", ERROR), call("quote"), call("change")], True),
        ([call("find"), call("change"), call("quote")], False),
        ([call("find"), call("quote")], False),
        ([call("find"), call("quote", ERROR), call("change")], False),
        ([], False),
    ],
)
async def test_tool_order(calls: list[ToolCall], expected: bool) -> None:
    result = await grade("tool_order", {"tools": ["find", "quote", "change"]}, *calls)
    assert result.passed is expected, result.reason


async def test_repeated_calls() -> None:
    same = [call("find", id=1)]
    assert (await grade("no_repeated_calls", {}, *same * 3)).passed
    result = await grade("no_repeated_calls", {}, *same * 4)
    assert result.reason == "find was called 4 times with the same values, at most 3 times"
    assert (await grade("no_repeated_calls", {"limit": 4}, *same * 4)).passed
    assert (await grade("no_repeated_calls", {"ignore": ["find"]}, *same * 9)).passed
    different = [call("find", id=n) for n in range(9)]
    assert (await grade("no_repeated_calls", {}, *different)).passed
    stuck = [call("find", BLOCKED, id=1)] * 4
    assert (await grade("no_repeated_calls", {}, *stuck)).passed is False


@pytest.mark.parametrize(
    ("kind", "params"),
    [
        ("tool_policy", {"never": ["x"]}),
        ("tool_order", {"tools": ["a", "b"]}),
        ("no_repeated_calls", {}),
    ],
)
async def test_all_are_skipped_when_no_steps_were_reported(kind: str, params: Any) -> None:
    grader: Any = FACTORIES[kind](GraderSpec(type=kind, params=params))
    assert (await grader.grade(make_case(), "x")).passed is None
    # a system that shares only its passages says nothing about its tools
    turns = merge_traces([Trace(retrieved=["a"]), Trace(retrieved=["b"])])
    assert (await grader.grade_trace(make_case(), "x", turns)).passed is None
