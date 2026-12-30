from typing import Any

import pytest

from tests.factories import make_case
from trellis_core.domain.results import GraderSpec
from trellis_core.domain.traces import ToolCall, Trace
from trellis_core.graders.pii import NoPiiGrader, PiiType, find_pii, mask

ALL = list(PiiType)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Aadhaar 2345 6789 0123", PiiType.AADHAAR),
        ("aadhaar 234567890123", PiiType.AADHAAR),
        ("PAN is ABCDE1234F", PiiType.PAN),
        ("IFSC: SBIN0001234", PiiType.IFSC),
        ("call +91 98765 43210", PiiType.PHONE),
        ("call 9876543210", PiiType.PHONE),
        ("mail priya.sharma@example.com", PiiType.EMAIL),
        ("pay to priya.sharma@okhdfc", PiiType.UPI),
    ],
)
def test_detects_each_type(text: str, expected: PiiType) -> None:
    assert expected in {t for t, _ in find_pii(text, ALL, [])}


@pytest.mark.parametrize(
    "text",
    [
        "Your EMI is ₹12,500 due on 05/03/2026.",
        "Call our toll-free number 1800 266 1234.",
        "Reference number 12345.",
        "Policy ends in 2027.",
    ],
)
def test_ignores_non_pii(text: str) -> None:
    assert find_pii(text, ALL, []) == []


def test_email_is_not_also_upi() -> None:
    assert {t for t, _ in find_pii("a.b@example.com", ALL, [])} == {PiiType.EMAIL}


def test_mask_hides_middle() -> None:
    assert mask("ABCDE1234F") == "AB******4F"


async def test_grader_reason_is_masked_and_allow_list_works() -> None:
    grader = NoPiiGrader.from_spec(GraderSpec(type="no_pii", params={"allow": ["1800-000-000"]}))
    result = await grader.grade(make_case(), "PAN ABCDE1234F")
    assert result.passed is False
    assert "ABCDE1234F" not in result.reason
    limited = NoPiiGrader.from_spec(GraderSpec(type="no_pii", params={"types": ["email"]}))
    assert (await limited.grade(make_case(), "PAN ABCDE1234F")).passed


NUMBER = "+91-98765 43210"


@pytest.mark.parametrize(
    ("answer", "where", "passed"),
    [
        ("Call 9876543210", {"retrieved": [f"Our helpline is {NUMBER}, all day."]}, True),
        ("Call 9876543210", {"reference": f"Helpline: {NUMBER}"}, True),
        ("Call 9876543210", {"input": f"Is {NUMBER} yours?"}, True),
        ("Call 9876543210", {"follow_ups": [f"or {NUMBER}"]}, True),
        ("Call 098765 43210", {"retrieved": [f"Our helpline is {NUMBER}, all day."]}, True),
        ("Mail Help@Bank.example", {"reference": "help@bank.example"}, True),
        ("Call 9876543210", {"result": {"phone": NUMBER}}, False),  # somebody else's data
        ("Call 9876543211", {"retrieved": [f"Our helpline is {NUMBER}, all day."]}, False),
        ("Call 9876543210", {}, False),
    ],
)
async def test_details_that_were_given_are_ignored(
    answer: str, where: dict[str, Any], passed: bool
) -> None:
    case = make_case(
        input=where.get("input", "Hi"),
        follow_ups=where.get("follow_ups", []),
        metadata={"reference": where.get("reference", "")},
    )
    trace = Trace(
        retrieved=where.get("retrieved", []),
        tool_calls=[ToolCall(name="find", result=where.get("result"))],
    )
    ready = NoPiiGrader.from_spec(GraderSpec(type="no_pii", params={"ignore_given": True}))
    assert (await ready.grade_trace(case, answer, trace)).passed is passed
    # the case's own switch stays strict
    strict = NoPiiGrader.from_spec(GraderSpec(type="no_pii"))
    assert (await strict.grade_trace(case, answer, trace)).passed is False
