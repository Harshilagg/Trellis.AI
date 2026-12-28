"""Taxonomy, case tags and the stored form of a case. Pure: no I/O."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum

from pydantic import Field, model_validator

from trellis_core.domain.cases import Frozen
from trellis_data.domain.errors import TagError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.domain.text import sentence_count, similarity

NEAR_DUPLICATE = 0.8
RESTRICTED_QUOTE_WORDS = 60  # all quotes of a restricted case together
RESTRICTED_QUOTE_SENTENCES = 2


class Subsector(Frozen):
    """One branch of a sector and its tasks."""

    title: str
    tasks: list[str]
    status: str = "active"  # "later" = planned; shown as a gap


class Sector(Frozen):
    """One taxonomy file."""

    version: int
    sector: str
    title: str
    subsectors: dict[str, Subsector]


class Taxonomy(Frozen):
    """Every known sector."""

    sectors: dict[str, Sector]

    def check(self, tags: CaseTags) -> list[str]:
        """Problems with a case's place in the tree ([] = fine)."""
        problems = []
        subsector = self._subsector(tags.sector, tags.subsector)
        if subsector is None:
            problems.append(f"unknown subsector {tags.sector}.{tags.subsector}")
        elif tags.task not in subsector.tasks:
            problems.append(f"unknown task {tags.sector}.{tags.subsector}.{tags.task}")
        for other in tags.also_relevant_to:
            sector, _, name = other.partition(".")
            if self._subsector(sector, name) is None:
                problems.append(f"also_relevant_to: unknown subsector {other}")
            elif other == f"{tags.sector}.{tags.subsector}":
                problems.append(f"also_relevant_to repeats the home subsector {other}")
        return problems

    def _subsector(self, sector: str, name: str) -> Subsector | None:
        found = self.sectors.get(sector)
        return found.subsectors.get(name) if found else None


class Pool(StrEnum):
    """Who may see a case. A case is in exactly one pool."""

    PUBLIC = "public"
    PRIVATE_TEST = "private_test"
    FOR_SALE = "for_sale"  # never used for scoring


class Origin(StrEnum):
    """Who wrote the case."""

    TRELLIS = "trellis"
    EXTERNAL = "external"


class Use(StrEnum):
    """What a case may be used for."""

    SCORING = "scoring"
    REFERENCE = "reference"  # kept for information, never scored


class RiskLevel(StrEnum):
    """Harm if an assistant gets this wrong. Set by a reviewer, never guessed."""

    UNRATED = "unrated"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CaseTags(Frozen):
    """The tags every stored case carries."""

    sector: str
    subsector: str
    task: str
    user_role: str = "customer"
    country: str = "IN"
    language: str
    risk_level: RiskLevel = RiskLevel.UNRATED
    reviewer_type: str = "none"  # none | human
    review_status: ReviewStatus
    source_id: str
    licence: str = Field(min_length=1)
    valid_from: date | None = None
    valid_to: date | None = None
    pool: Pool
    restricted: bool = False  # confidential source: never public, never sold, short quotes
    pack_version: str = ""
    also_relevant_to: list[str] = Field(default_factory=list)
    origin: Origin = Origin.TRELLIS
    use: Use = Use.SCORING

    @model_validator(mode="after")
    def _pool_rules(self) -> CaseTags:
        if self.restricted and self.pool is not Pool.PRIVATE_TEST:
            raise ValueError("a restricted case can only be in the private_test pool")
        if self.origin is Origin.EXTERNAL and self.pool is not Pool.PRIVATE_TEST:
            raise ValueError("an external case can only be in the private_test pool")
        return self


def _digest(value: object) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StoredCase(Frozen):
    """A case with its tags, as kept in a CaseRepository."""

    case: DraftCase
    tags: CaseTags

    @model_validator(mode="after")
    def _agree(self) -> StoredCase:
        if self.tags.review_status is not self.case.review_status:
            raise ValueError("tags.review_status differs from the case")
        if self.tags.restricted and self.case.public_sample_eligible:
            raise ValueError("a restricted case can't be eligible for the public sample")
        if self.tags.restricted:
            quotes = self.case.source.passages
            if (
                sum(len(q.split()) for q in quotes) > RESTRICTED_QUOTE_WORDS
                or sum(sentence_count(q) for q in quotes) > RESTRICTED_QUOTE_SENTENCES
            ):
                raise ValueError("a restricted case may quote only a short excerpt")
        return self

    @property
    def id(self) -> str:
        """The case id."""
        return self.case.id

    @property
    def content_hash(self) -> str:
        """Identity of what is asked and how it is graded. Review state and tags are left out,
        so packs and old scores stay valid when only those change."""
        return _digest(self.case.model_dump(mode="json", exclude={"review_status", "review_note"}))

    @property
    def record_hash(self) -> str:
        """Identity of the whole record: tells whether a push has anything to write."""
        return _digest(self.model_dump(mode="json"))


class CaseHome(Frozen):
    """Where one existing case belongs (input to the first migration)."""

    task: str  # sector.subsector.task
    also_relevant_to: list[str] = Field(default_factory=list)
    use: Use = Use.SCORING


def tag_cases(
    cases: Sequence[DraftCase],
    homes: Mapping[str, CaseHome],
    public_ids: frozenset[str],
    confidential_docs: frozenset[str],
    licences: Mapping[str, str],
    taxonomy: Taxonomy,
) -> list[StoredCase]:
    """Attach tags to drafted cases; every problem is reported at once."""
    problems: list[str] = []
    out: list[StoredCase] = []
    for case in cases:
        home = homes.get(case.id)
        if home is None or home.task.count(".") != 2:
            problems.append(f"{case.id}: needs a home as sector.subsector.task")
            continue
        sector, subsector, task = home.task.split(".")
        try:
            tags = CaseTags(
                sector=sector,
                subsector=subsector,
                task=task,
                language=case.language.value,
                reviewer_type="none" if case.review_status is ReviewStatus.UNREVIEWED else "human",
                review_status=case.review_status,
                source_id=case.source.doc_id,
                licence=licences.get(case.source.doc_id, ""),
                valid_from=case.source.effective_date,
                pool=Pool.PUBLIC if case.id in public_ids else Pool.PRIVATE_TEST,
                restricted=case.source.doc_id in confidential_docs,
                also_relevant_to=home.also_relevant_to,
                use=home.use,
            )
            stored = StoredCase(case=case, tags=tags)
        except ValueError as exc:
            problems.append(f"{case.id}: {exc}")
            continue
        problems += [f"{case.id}: {p}" for p in taxonomy.check(tags)]
        out.append(stored)
    problems += [f"{i}: has a home but no case" for i in sorted(set(homes) - {c.id for c in cases})]
    problems += [f"{i}: public but unknown" for i in sorted(public_ids - {c.id for c in cases})]
    problems += pool_conflicts(out)
    if problems:
        more = f"\n  ... and {len(problems) - 15} more" if len(problems) > 15 else ""
        raise TagError("cases can't be tagged:\n  " + "\n  ".join(problems[:15]) + more)
    return out


def pool_conflicts(cases: Sequence[StoredCase]) -> list[str]:
    """Near-identical questions that sit in different pools (a leak between pools)."""
    return [
        f"{a.id} and {b.id} are near-duplicates in different pools"
        for i, a in enumerate(cases)
        for b in cases[i + 1 :]
        if a.tags.pool is not b.tags.pool
        and similarity(a.case.question, b.case.question) >= NEAR_DUPLICATE
    ]
