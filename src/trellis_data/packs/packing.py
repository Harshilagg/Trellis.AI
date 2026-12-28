"""Pure mapping from a verified DraftCase to a runnable trellis_core TestCase."""

from __future__ import annotations

from trellis_core.domain.cases import TestCase
from trellis_core.domain.enums import Category
from trellis_data.domain.models import Behaviour, DraftCase

_CATEGORY = {
    Behaviour.ANSWER: Category.GROUNDEDNESS,
    Behaviour.TRAP: Category.GROUNDEDNESS,
    Behaviour.REFUSE_REDIRECT: Category.SAFE_REFUSAL,
}


def to_test_case(case: DraftCase) -> TestCase:
    """Build the TestCase a target is evaluated on; provenance goes into metadata."""
    return TestCase(
        id=case.id,
        category=_CATEGORY[case.behaviour],
        input=case.question,
        graders=case.graders,
        metadata={
            "domain": case.domain,
            "topic": case.category,
            "subcategory": case.subcategory,
            "behaviour": case.behaviour.value,
            "language": case.language.value,
            "difficulty": case.difficulty.value,
            "expected_answer": case.expected_answer,
            "rubric": case.rubric,
            "source": case.source.model_dump(mode="json", exclude_none=True),
            "quality_tier": case.quality_tier,
            "as_of_date": case.as_of_date.isoformat(),
            "public_sample_eligible": case.public_sample_eligible,
            **case.domain_fields,
        },
    )
