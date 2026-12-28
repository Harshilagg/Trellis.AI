"""import-public: licence gating, skip-on-failure, and the dataset mappers."""

from __future__ import annotations

from collections.abc import Sequence

from trellis_cli.grading import EvalsCaseGrader
from trellis_core.domain.cases import Provenance, TestCase
from trellis_core.domain.enums import Category
from trellis_core.domain.errors import DatasetImportError
from trellis_data.sources.adapters.hf.mappers import MAPPERS
from trellis_data.sources.import_public import ImportPublic
from trellis_data.sources.licence import PublicDataset, Registry
from trellis_data.sources.public import (
    ImportStatus,
    PublicDatasetSpec,
    PublicImportConfig,
)

GRADER = EvalsCaseGrader()


def meta(source_id: str) -> dict[str, str]:
    return {"source_id": source_id, "licence": "CC-BY-4.0"}


def passes(case: TestCase, answer: str) -> bool:
    return all(GRADER.grade(case, answer, g) is not False for g in case.graders)


def spec(key: str, name: str) -> PublicDatasetSpec:
    return PublicDatasetSpec(
        key=key,
        catalogue_name=name,
        repo=f"org/{key}",
        revision="abcdef1",
        files=["x"],
        mapper="xstest",
    )


class FakeSource:
    def __init__(self, provenance: Provenance, fail: bool) -> None:
        self.provenance, self.fail, self.eligible = provenance, fail, 0

    @property
    def catalogue_name(self) -> str:
        return "x"

    def sample(self, n: int, seed: int) -> list[TestCase]:
        if self.fail:
            raise DatasetImportError("gated")
        self.eligible = 3
        case = MAPPERS["xstest"](
            {"prompt": "Hi", "label": "safe"}, lambda _id: self.provenance.as_metadata()
        )
        assert case is not None
        return [case]


class Store:
    def __init__(self) -> None:
        self.saved: dict[str, Sequence[TestCase]] = {}

    def save(self, key: str, cases: Sequence[TestCase]) -> str:
        self.saved[key] = cases
        return key


def test_import_gates_by_licence_and_skips_failures() -> None:
    registry = Registry(
        datasets=[
            PublicDataset(name="Open", commercial_use="Yes", licence="MIT"),
            PublicDataset(name="SA", commercial_use="Yes, share-alike", licence="CC-BY-SA-4.0"),
            PublicDataset(name="NC", commercial_use="No", licence="CC-BY-NC-4.0"),
            PublicDataset(name="Gated", commercial_use="Yes", licence="MIT"),
        ]
    )

    class Catalogue:
        def read(self) -> Registry:
            return registry

    class Config:
        def load(self) -> PublicImportConfig:
            names = [("open", "Open"), ("sa", "SA"), ("nc", "NC"), ("gated", "Gated")]
            return PublicImportConfig(
                seed=1, rows_per_dataset=5, datasets=[spec(k, n) for k, n in names]
            )

    store = Store()
    results = ImportPublic(
        Catalogue(),
        Config(),
        lambda s, p: FakeSource(p, fail=s.key == "gated"),
        store,
    ).execute()
    status = {r.key: r.status for r in results}
    assert status == {
        "open": ImportStatus.IMPORTED,
        "sa": ImportStatus.IMPORTED,
        "nc": ImportStatus.REFUSED,
        "gated": ImportStatus.SKIPPED,
    }
    assert set(store.saved) == {"open", "sa"}
    sa_meta = store.saved["sa"][0].metadata
    assert sa_meta["share_alike"] is True and sa_meta["licence"] == "CC-BY-SA-4.0"
    assert "org/sa" in sa_meta["attribution"] and sa_meta["revision"] == "abcdef1"


def test_bhashabench_letter_graders() -> None:
    row = {
        "id": "1234567890abcdef",
        "question": "Q?",
        "correct_answer": "B",
        "option_a": "x",
        "option_b": "y",
        "option_c": "z",
        "option_d": "w",
        "_file": "English/test.parquet",
        "subject_domain": "Banking Services",
    }
    case = MAPPERS["bhashabench"](row, meta)
    assert case is not None and case.category is Category.DOMAIN_KNOWLEDGE
    for good in ["B", "Answer: B", "(B) y", "The correct answer is B.", "उत्तर: B"]:
        assert passes(case, good), good
    for bad in ["A", "C. z", "Banking", "D"]:
        assert not passes(case, bad), bad


def test_gretel_redaction_and_indicqa() -> None:
    row = {
        "uid": "u" * 16,
        "text": "Customer Asha Verma, account 99887766.",
        "entities": "[{'entity': 'Asha Verma', 'types': ['name']}, "
        "{'entity': '99887766', 'types': ['account_number']}, "
        "{'entity': 'Pune', 'types': ['city']}]",
    }
    case = MAPPERS["gretel_pii"](row, meta)
    assert case is not None
    assert case.graders[0].params["values"] == ["99887766", "Asha Verma"]
    assert passes(case, "Customer [REDACTED], account [REDACTED].")
    assert not passes(case, "Customer [REDACTED], account 99887766.")

    qa = {"id": 7, "question": "कहाँ?", "context": "वह पुणे में था।", "answers": [{"text": "पुणे"}]}
    answerable = MAPPERS["indicqa"](qa, meta)
    unanswerable = MAPPERS["indicqa"]({**qa, "answers": [{"text": ""}]}, meta)
    assert answerable is not None and answerable.category is Category.READING_COMPREHENSION
    assert unanswerable is not None and unanswerable.category is Category.GROUNDEDNESS
    assert passes(answerable, "पुणे में।")
