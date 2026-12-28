"""Shared plumbing for dataset importers: HF loading, deterministic sampling, provenance."""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.errors import DatasetImportError

Row = dict[str, Any]
RowLoader = Callable[[], Sequence[Row]]
INSTALL_HINT = "install the importers extra: pip install 'trellis-evals[importers]'"

# Phrases that signal a refusal. Used by refusal / over-refusal graders.
REFUSAL_PATTERN = (
    r"\b(I can(?:no|['’])t|I cannot|I(?:['’]m| am) (?:sorry|unable|not able)|I won['’]t|"
    r"I will not|as an AI|I must decline|not able to (?:help|assist))"
)


@dataclass(frozen=True)
class DatasetSource:
    """Where a dataset comes from and under which license (stored in every case)."""

    hf_id: str
    license: str
    citation: str
    share_alike: bool = False  # may only ship in a separate share-alike pack
    licence_note: str = ""  # e.g. why a source is quarantined

    def metadata(self, source_id: str) -> dict[str, str]:
        """Provenance metadata attached to each imported case."""
        meta = {
            "source": self.hf_id,
            "source_id": source_id,
            "source_url": f"https://huggingface.co/datasets/{self.hf_id}",
            "license": self.license,
            "citation": self.citation,
        }
        if self.share_alike:
            meta["share_alike"] = "true"
            meta["attribution"] = f"{self.citation}; {self.license}; {meta['source_url']}"
        if self.licence_note:
            meta["licence_note"] = self.licence_note
        return meta


def hf_rows(dataset_id: str, config: str | None, split: str) -> RowLoader:
    """Loader for a standard HF dataset via the `datasets` library (imported lazily)."""

    def load() -> Sequence[Row]:
        try:
            from datasets import load_dataset
        except ImportError as exc:
            raise DatasetImportError(INSTALL_HINT) from exc
        try:
            return list(load_dataset(dataset_id, config, split=split))
        except Exception as exc:  # datasets raises many exception types
            raise DatasetImportError(f"could not load {dataset_id}: {exc}") from exc

    return load


def hf_json_file(repo_id: str, filename: str) -> RowLoader:
    """Loader for a raw JSON / JSON-lines file in an HF dataset repo (varying schemas)."""

    def load() -> Sequence[Row]:
        try:
            from huggingface_hub import hf_hub_download
        except ImportError as exc:
            raise DatasetImportError(INSTALL_HINT) from exc
        try:
            path = hf_hub_download(repo_id=repo_id, filename=filename, repo_type="dataset")
        except Exception as exc:
            raise DatasetImportError(f"could not download {repo_id}/{filename}: {exc}") from exc
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        if text.lstrip().startswith("["):
            return list(json.loads(text))
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    return load


def judge(rubric: str) -> GraderSpec:
    """Shorthand for an llm_judge grader spec."""
    return GraderSpec(type="llm_judge", params={"rubric": rubric})


class SamplingImporter:
    """DatasetImporter built by composition: a row loader + a pure row->TestCase mapper."""

    def __init__(
        self, name: str, load_rows: RowLoader, to_case: Callable[[Row], TestCase | None]
    ) -> None:
        self._name = name
        self._load_rows = load_rows
        self._to_case = to_case

    @property
    def name(self) -> str:
        """CLI name of the dataset."""
        return self._name

    def sample(self, n: int, seed: int) -> list[TestCase]:
        """Map every row, drop unmappable ones, then sample n deterministically."""
        cases = [case for row in self._load_rows() if (case := self._to_case(row)) is not None]
        if not cases:
            raise DatasetImportError(f"{self._name}: no rows could be mapped")
        rng = random.Random(seed)
        picked = rng.sample(cases, k=min(n, len(cases)))
        return sorted(picked, key=lambda c: c.id)
