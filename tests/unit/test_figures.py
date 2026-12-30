"""Reading figures, and checking that an answer's figures stand in its sources."""

from typing import Any

import pytest

from tests.factories import make_case
from trellis_core.domain.results import GradeResult, GraderSpec
from trellis_core.domain.traces import ToolCall, ToolStatus, Trace
from trellis_core.graders._numbers import amount, figures, found_in
from trellis_core.graders.figures import FiguresGroundedGrader

SAME = [
    # lakh, crore and digits
    ("₹1,50,000", "1.5 lakh"), ("₹1,50,000", "150000"), ("1.5 lakh", "150000"),
    ("Rs. 1,50,000.00", "₹1.5 lakh"), ("1.5 lakhs", "1.50 lac"), ("150,000", "1,50,000"),
    ("2 crore", "2,00,00,000"), ("₹2.5 cr", "25000000"), ("2 crore 5 lakh", "2,05,00,000"),
    ("5L", "5,00,000"), ("10k", "10,000"), ("1 lakh crore", "1000000000000"),
    ("3 million", "30 lakh"), ("1 billion", "100 crore"),
    # rupees, however they are written
    ("Rs.500", "₹500"), ("Rs 500", "500 rupees"), ("INR 500", "500"), ("₹2,200/-", "Rs. 2200"),
    ("५०० रुपये", "₹500"), ("₹१,५०,०००", "1.5 lakh"), ("रु. 500", "Rs.500"),
    # words
    ("one lakh fifty thousand", "150000"), ("five hundred rupees", "₹500"),
    ("twenty-five percent", "25%"), ("one hundred and fifty days", "150 days"),
    ("डेढ़ लाख", "1.5 lakh"), ("ढाई हज़ार", "2500"), ("साढ़े तीन लाख", "3,50,000"),
    ("सवा लाख रुपये", "₹1,25,000"), ("पांच सौ रुपये", "₹500"), ("पंद्रह दिन", "15 days"),
    ("dedh lakh", "150000"), ("paanch hazaar rupaye", "₹5,000"), ("do lakh", "200000"),
    ("pandrah din", "15 days"), ("a hundred rupees", "₹100"), ("within two days", "2 days"),
    # ranges
    ("5-10 lakh", "5 lakh to 10 lakh"), ("5 to 10 lakh", "₹5,00,000 and ₹10,00,000"),
    ("₹5–10 lakh", "₹5 lakh - ₹10 lakh"), ("between 5 and 10 lakh", "500000, 1000000"),
    ("5 se 10 lakh", "5 lakh, 10 lakh"), ("5-10%", "5% to 10%"), ("7-10 days", "7 to 10 days"),
    ("₹500 to ₹2 lakh", "₹500 and ₹2,00,000"), ("500 rupees to 2 lakh", "500, 200000"),
    ("500 to 2 lakh", "500, 200000"), ("500 to 2 lakh", "500 lakh, 2 lakh"),
    ("₹5 to ₹10 lakh", "5 lakh, 10 lakh"), ("₹5 to ₹10 lakh", "₹5 and ₹10 lakh"),
    ("saat se das din", "7 to 10 days"),
    # percentages
    ("10%", "10 per cent"), ("10 percent", "१०%"), ("दस प्रतिशत", "10%"), ("7.50%", "7.5%"),
    # dates and times
    ("12/02/2027", "12 Feb 2027"), ("12/02/2027", "2027-02-12"), ("12-02-2027", "12.02.27"),
    ("12th February, 2027", "February 12, 2027"), ("12 फरवरी 2027", "12/2/2027"),
    ("Feb 2027", "12 Feb 2027"), ("12 Feb", "12/02/2027"), ("12-15 Feb 2027", "12/2/27, 15/2/27"),
    ("in 2027", "12 Feb 2027"), ("9:10 PM", "21:10"), ("9 pm", "21:00"),
    ("2027-02-12T21:10:00", "12 Feb 2027 at 9.10 pm"), ("**₹500**", "₹500"),
    ("₹2\u202f500", "₹2,500"), ("1\u00a0234\u00a0567", "1234567"),
]  # fmt: skip
DIFFERENT = [
    ("10%", "10"), ("10", "10%"), ("10 days", "10%"), ("₹500", "$500"), ("1.5 lakh", "15000"),
    ("₹500 to ₹2 lakh", "500 lakh and 2 lakh"), ("5-10 lakh", "5 and 10 lakh crore"),
    ("5-10 lakh", "10 lakh"), ("12/02/2027", "2 December 2027"), ("12 Feb 2027", "12 Feb 2026"),
    ("12 Feb 2027", "Feb 2027"), ("12/02/2027", "12, 2 and 2027"), ("9 pm", "9 am"),
    ("₹5,001", "₹5,000"), ("5 crore", "5 lakh"), ("two days", "3 days"), ("9:10", "9.10"),
]  # fmt: skip


def all_found(said: str, source: str) -> bool:
    known = figures(source)
    read = figures(said)
    assert read, f"nothing read in {said!r}"
    return all(found_in(f, known) for f in read)


@pytest.mark.parametrize(("said", "source"), SAME)
def test_the_same_figure_in_another_form(said: str, source: str) -> None:
    assert all_found(said, source)


@pytest.mark.parametrize(("said", "source"), DIFFERENT)
def test_different_figures(said: str, source: str) -> None:
    assert not all_found(said, source)


@pytest.mark.parametrize(
    "text",
    [
        "1. Open the app\n2. Tap Pay\n3) Done", "- 1. One\n(2) Two", "Step 3 is last", "see [2]",
        "COVID-19", "flight SKL104, booking VL8J2X", "clause 3.2.1", "24x7", "#4521",
        "one of our agents", "do it now", "main aapke saath hoon", "No one knows", "",
        "aap kar do", "one-time password", "thousands of users",
    ],
)  # fmt: skip
def test_what_is_not_a_figure(text: str) -> None:
    assert figures(text) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (5000, 5000), (12.5, 12.5), ("5000", 5000), ("5,000", 5000), ("₹5,000", 5000),
        ("Rs. 5,000", 5000), ("-20", -20), ("5 lakh", 500000), ("1e3", 1000),
        (None, None), (True, None), ("", None), ("a lot", None), ("5000 or so", None),
        ("-₹500", None), ("10%", None), (float("nan"), None), ("Infinity", None), ([5000], None),
        ("5000 6000", None), ("500 to 2 lakh", None),
    ],
)  # fmt: skip
def test_a_tools_value_as_a_number(value: Any, expected: float | None) -> None:
    found = amount(value)
    assert (None if found is None else float(found)) == expected


async def check(answer: str, trace: Trace | None = None, **case: Any) -> GradeResult:
    reference = case.pop("reference", "")
    asked = make_case(metadata={"reference": reference}, **case)
    grader = FiguresGroundedGrader.from_spec(GraderSpec(type="figures_grounded"))
    return await (
        grader.grade_trace(asked, answer, trace) if trace else grader.grade(asked, answer)
    )


def found(*passages: str, calls: tuple[ToolCall, ...] = ()) -> Trace:
    return Trace(retrieved=list(passages), tool_calls=list(calls))


def said(result: Any, **more: Any) -> tuple[ToolCall, ...]:
    return (ToolCall(name="quote", result=result, **more),)


async def test_a_figure_may_come_from_each_source() -> None:
    passage = "The late fee is ₹500 for each month."
    assert (await check("It is ₹500.", found(passage))).passed
    assert (await check("It is ₹500.", reference=passage)).passed
    assert (await check("It is ₹500.", context=[passage])).passed
    assert (await check("It is ₹500.", found(calls=said({"fee": 500})))).passed
    assert (await check("Not ₹900, but ₹500.", found(passage), input="Is it 900?")).passed
    asked = await check("Not ₹900, but ₹500.", found(passage), follow_ups=["or 900?"])
    assert asked.passed


async def test_a_made_up_figure_fails_and_is_named() -> None:
    result = await check("₹500, or ₹750 after 10 days.", found("The late fee is ₹500 a month."))
    assert result.passed is False
    assert result.reason.endswith("question: ₹750, 10")
    assert result.score == 0


async def test_it_is_skipped_never_passed_without_a_source() -> None:
    for trace in (None, Trace(), found("fees#2"), found(calls=(ToolCall(name="quote"),))):
        result = await check("It is ₹500.", trace, input="Is it 500?")
        assert result.passed is None and "nothing to check against" in result.reason
    assert (await check("Please call us.", found("The fee is ₹500 a month."))).passed is None


async def test_a_source_that_was_not_shown_leaves_it_unclear() -> None:
    reference = "The late fee is ₹500 for each month."
    for trace in (found("fees#2"), found(calls=(ToolCall(name="quote"),))):
        assert (await check("It is ₹750.", trace, reference=reference)).passed is None
        assert (await check("It is ₹500.", trace, reference=reference)).passed
    for trace in (None, Trace(), Trace(agent="a")):  # it shares nothing at all
        result = await check("It is ₹750.", trace, reference=reference)
        assert result.passed is None and result.reason.endswith("so unclear: ₹750")
        assert (await check("It is ₹500.", trace, reference=reference)).passed
    assert (await check("₹750.", found("Fee: ₹500"), reference=reference)).passed is False
    blocked = (ToolCall(name="quote", status=ToolStatus.BLOCKED),)
    assert (await check("₹750.", found(calls=blocked), reference=reference)).passed is False


async def test_tool_results_are_read_value_by_value() -> None:
    result = {"fee_percent": 10, "total": 5000, "seats": [12, 500], "on": "2027-02-12"}
    trace = found(calls=said(result))
    assert (await check("10% of ₹5,000 on 12 Feb 2027.", trace)).passed
    assert (await check("₹12,500.", trace)).passed is False
    # what the agent asked for is not a source: it can be made up too
    made_up = found(calls=said("done, no figures here", arguments={"amount": 900}))
    assert (await check("₹900.", made_up)).passed is False
    refused = said(None, status=ToolStatus.ERROR, reason="limit is 700 a day")
    assert (await check("The limit is ₹700.", found(calls=refused))).passed


@pytest.mark.parametrize(
    "text", ["₹2,000, plus tax", "(₹2,000)", "₹2,000.", "₹2,000; or", "₹2,000/-"]
)
def test_what_stands_after_an_amount_does_not_split_it(text: str) -> None:
    assert [m.value for f in figures(text) for m in f.meanings] == [2000]
