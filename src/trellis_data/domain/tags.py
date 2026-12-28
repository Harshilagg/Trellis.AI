"""Taxonomy, case tags and the stored form of a case. Pure: no I/O."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from pydantic import Field, model_validator

from trellis_core.domain.cases import Frozen
from trellis_data.domain.errors import TagError
from trellis_data.domain.models import DraftCase, ReviewStatus
from trellis_data.domain.text import sentence_count

RESTRICTED_QUOTE_WORDS = 60  # all quotes of a restricted case together
RESTRICTED_QUOTE_SENTENCES = 2
DOCTOR = "doctor"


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
    reviewer_type: str = "none"  # none | human | doctor (a doctor must review it)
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


@dataclass(frozen=True)
class Located:
    """Where a stored case is, without its content."""

    path: str
    record_hash: str
    tags: CaseTags


def case_path(case: StoredCase) -> str:
    """The document path of a case: its home in the taxonomy."""
    t = case.tags
    return "/".join(("cases", t.sector, t.subsector, t.task, "items", case.id))


def located(cases: Iterable[StoredCase]) -> dict[str, Located]:
    """Case id -> where it is stored."""
    return {c.id: Located(case_path(c), c.record_hash, c.tags) for c in cases}


def _reviewer(case: DraftCase) -> str:
    """Who reviewed the case, or who must: a doctor's case says so before it is reviewed."""
    if case.domain_fields.get("reviewer") == DOCTOR:
        return DOCTOR
    waiting = case.review_status in (ReviewStatus.DRAFT, ReviewStatus.UNREVIEWED)
    return "none" if waiting else "human"


def with_case(stored: StoredCase, case: DraftCase) -> StoredCase:
    """The same record holding an edited case; tags that follow from the case are updated."""
    changes = {
        "language": case.language.value,
        "review_status": case.review_status,
        "reviewer_type": _reviewer(case),
        "source_id": case.source.doc_id,
        "valid_from": case.source.effective_date,
    }
    return StoredCase(case=case, tags=CaseTags(**{**stored.tags.model_dump(), **changes}))


def not_scorable(tags: CaseTags) -> str | None:
    """Why a case must never be scored, or None if it may be."""
    if tags.pool is Pool.FOR_SALE:
        return "it is in the for_sale pool"
    if tags.use is Use.REFERENCE:
        return "it is a reference case"
    if tags.review_status is ReviewStatus.DRAFT:
        return "it is a draft that was not reviewed yet"
    if tags.review_status is ReviewStatus.REJECTED:
        return "it was rejected in review"
    return None


class NewCase(Frozen):
    """One line of a drafting file: a case and its place in the taxonomy."""

    home: str  # sector.subsector.task
    also_relevant_to: list[str] = Field(default_factory=list)
    case: DraftCase


def tag_new(
    new: Sequence[NewCase],
    confidential_docs: frozenset[str],
    licences: Mapping[str, str],
    taxonomy: Taxonomy,
) -> list[StoredCase]:
    """New cases as they are stored: always a draft, always private."""
    problems: list[str] = []
    out: list[StoredCase] = []
    for item in new:
        case = item.case.model_copy(update={"review_status": ReviewStatus.DRAFT})
        sector, _, rest = item.home.partition(".")
        subsector, _, task = rest.partition(".")
        if case.domain != sector:
            problems.append(f"{case.id}: domain is {case.domain!r} but its home is {item.home!r}")
        try:
            tags = CaseTags(
                sector=sector,
                subsector=subsector,
                task=task,
                language=case.language.value,
                review_status=ReviewStatus.DRAFT,
                reviewer_type=_reviewer(case),
                source_id=case.source.doc_id,
                licence=licences.get(case.source.doc_id, ""),
                valid_from=case.source.effective_date,
                pool=Pool.PRIVATE_TEST,
                restricted=case.source.doc_id in confidential_docs,
                also_relevant_to=item.also_relevant_to,
            )
            stored = StoredCase(case=case, tags=tags)
        except ValueError as exc:
            problems.append(f"{case.id}: {exc}")
            continue
        problems += [f"{case.id}: {p}" for p in taxonomy.check(tags)]
        out.append(stored)
    ids = [c.id for c in out]
    problems += [f"{i}: used twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
    if problems:
        more = f"\n  ... and {len(problems) - 15} more" if len(problems) > 15 else ""
        raise TagError("cases can't be tagged:\n  " + "\n  ".join(problems[:15]) + more)
    return out
