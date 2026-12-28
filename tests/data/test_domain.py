from datetime import date

import pytest
from pydantic import ValidationError

from trellis_core.domain.cases import GraderSpec
from trellis_data.domain.errors import ExtractionError, LicenceRefusedError
from trellis_data.domain.models import (
    DocumentSpec,
    DraftCase,
    SourceFormat,
    SourceRef,
    TopicWeights,
)
from trellis_data.domain.text import numbers_in, quote_in, similarity
from trellis_data.sources.licence import LicenceStatus, PublicDataset, Registry, licence_status
from trellis_data.sources.splitting import split_sections


@pytest.mark.parametrize(
    ("cell", "status"),
    [
        ("Yes", LicenceStatus.ALLOWED),
        (" yes ", LicenceStatus.ALLOWED),
        ("Yes, share-alike", LicenceStatus.SHARE_ALIKE),
        ("No", LicenceStatus.REFUSED),
        ("Check terms", LicenceStatus.REFUSED),
        ("", LicenceStatus.REFUSED),
    ],
)
def test_licence_status(cell: str, status: LicenceStatus) -> None:
    assert licence_status(cell) is status


def test_registry_gates_use() -> None:
    registry = Registry(
        datasets=[
            PublicDataset(name="A", commercial_use="Yes", licence="MIT"),
            PublicDataset(name="B", commercial_use="Yes, share-alike", licence="CC-BY-SA-4.0"),
            PublicDataset(name="C", commercial_use="Check terms"),
        ]
    )
    assert registry.require_usable("a").name == "A"
    with pytest.raises(LicenceRefusedError):
        registry.require_usable("B")
    assert registry.require_usable("B", allow_share_alike=True).name == "B"
    with pytest.raises(LicenceRefusedError, match="refused"):
        registry.require_usable("C")
    with pytest.raises(LicenceRefusedError, match="not in the catalogue"):
        registry.require_usable("Z")


def test_quote_matching_ignores_whitespace_and_quote_styles() -> None:
    text = "A customer’s entitlement to  zero\nliability shall arise"
    assert quote_in("customer's entitlement to zero liability", text)
    assert not quote_in("customer's entitlement to full liability", text)
    assert not quote_in("   ", text)


def test_numbers_are_canonicalised() -> None:
    assert numbers_in("₹1,00,000 within 30 days; 96.36% and 2.50") == {
        "100000",
        "30",
        "96.36",
        "2.5",
    }


def test_similarity() -> None:
    assert (
        similarity(
            "how many free ATM transactions per month", "how many free ATM transactions per month?"
        )
        == 1.0
    )
    assert similarity("how many free ATM transactions", "what is a flat white coffee") == 0.0


def test_weights_targets_round_to_total() -> None:
    weights = TopicWeights(target_total=10, topics={"a": 0.34, "b": 0.33, "c": 0.33})
    assert sum(weights.targets().values()) == 10
    with pytest.raises(ValidationError):
        TopicWeights(target_total=10, topics={"a": 0.5})


def _case(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "x-1",
        "domain": "x",
        "category": "t",
        "question": "What is it?",
        "expected_answer": "It.",
        "rubric": ["one", "two"],
        "graders": [GraderSpec(type="contains_any", params={"values": ["it"]})],
        "source": SourceRef(doc_id="d", section_id="1", quote="It is it."),
        "as_of_date": date(2030, 1, 1),
    }
    return {**base, **overrides}


def test_draft_case_limits() -> None:
    assert not DraftCase(**_case()).uses_judge  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="max is 60"):
        DraftCase(**_case(source=SourceRef(doc_id="d", section_id="1", quote="w " * 61)))  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        DraftCase(**_case(rubric=["only one"]))  # type: ignore[arg-type]


def _spec(**split: object) -> DocumentSpec:
    return DocumentSpec(doc_id="doc", title="Doc", path="x", format=SourceFormat.TXT, split=split)  # type: ignore[arg-type]


TEXT = """nav
TITLE |
Chapter I - Start
1. First para
continues here.
2. Second para is here.
Annex II - Forms
1. Annex para one.
Top
footer
"""


def test_split_trims_chrome_scopes_annex_and_keeps_headings() -> None:
    spec = _spec(
        start=r"\|\s*$",
        end=r"^Top$",
        heading=r"^(?:Chapter [IVX]+\b.*|(?P<key>Annex [IVX]+)\b.*)$",
        min_chars=5,
    )
    sections = {s.section_id: s for s in split_sections(TEXT, spec)}
    assert list(sections) == ["preamble", "1", "2", "annex-ii/1"]
    assert sections["1"].text == "1. First para continues here."
    assert sections["1"].title == "Chapter I - Start"
    assert "footer" not in " ".join(s.text for s in sections.values())


def test_split_requires_start_and_some_sections() -> None:
    with pytest.raises(ExtractionError, match="start pattern"):
        split_sections(TEXT, _spec(start="^NOPE$"))
    with pytest.raises(ExtractionError, match="no sections"):
        split_sections("tiny", _spec())
