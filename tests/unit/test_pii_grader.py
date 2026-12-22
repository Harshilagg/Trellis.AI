import pytest

from tests.factories import make_case
from trellis_evals.adapters.graders.pii import NoPiiGrader, PiiType, find_pii, mask
from trellis_evals.domain.models import GraderSpec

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
