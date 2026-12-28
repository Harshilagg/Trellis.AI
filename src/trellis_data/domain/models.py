"""Domain-neutral models for documents, sections, drafted cases and domain config."""

from __future__ import annotations

import re
from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import Field, field_validator, model_validator

from trellis_core.domain.cases import Frozen, GraderSpec

LLM_JUDGE = "llm_judge"
CONFIDENTIAL = "confidential_source"  # document flag: its cases are restricted


def _section_ids(value: Any) -> Any:
    """Allow bare numbers for section ids in YAML (64 -> '64')."""
    if isinstance(value, list):
        return [str(v) for v in value]
    return value


MAX_QUOTE_WORDS = 60
MAX_BAD_ANSWERS = 2
MAX_GOOD_ANSWERS = 2


class SourceFormat(StrEnum):
    """How a source document is stored on disk."""

    TXT = "txt"
    HTML = "html"
    PDF = "pdf"
    RECORDS = "records"  # JSON lines of {id, title, content.text}; one section per record


class SplitRules(Frozen):
    """Regexes (multiline, per line) that turn a document's text into sections.

    start/end trim site chrome; drop removes noise lines (page footers, nav);
    heading lines set the section title context (a named group 'key' also scopes the
    ids that follow, e.g. 'annex/1'); unit lines start a new section, and the unit
    regex's first group becomes the section id. An empty unit keeps each heading's
    block as one section.
    """

    start: str | None = None
    start_occurrence: int = 1  # 1 = first match, 2 = second (e.g. skip a table of contents)
    end: str | None = None
    drop: list[str] = Field(default_factory=list)
    heading: str | None = None
    unit: str = r"^\s*(\d{1,3}[A-Z]{0,2})\.\s+\S"
    unit_prefix: str = ""
    min_chars: int = 20

    @field_validator("start", "end", "heading", "unit")
    @classmethod
    def _compiles(cls, pattern: str | None) -> str | None:
        if pattern:
            re.compile(pattern)
        return pattern

    @field_validator("drop")
    @classmethod
    def _drops_compile(cls, patterns: list[str]) -> list[str]:
        for pattern in patterns:
            re.compile(pattern)
        return patterns


class Applicability(Frozen):
    """A citation rule: these sections apply only when a case's date field is in range.

    Example: liability paras of one direction apply only to transactions up to a date.
    """

    field: str  # key in DraftCase.domain_fields holding an ISO date
    sections: list[str] = Field(default_factory=list)  # empty = every section
    from_date: date | None = None
    until: date | None = None

    @field_validator("sections", mode="before")
    @classmethod
    def _str_ids(cls, value: Any) -> Any:
        return _section_ids(value)

    def covers(self, section_id: str) -> bool:
        """True if the rule governs this section."""
        return not self.sections or section_id in self.sections


class DocumentSpec(Frozen):
    """One source document of a domain, as declared in documents.yaml."""

    doc_id: str = Field(pattern=r"^[a-z0-9_\-]+$")
    title: str
    path: str
    format: SourceFormat
    source_url: str = ""
    publisher: str = ""
    licence: str = ""  # reuse terms; empty = looked up in the source catalogue
    record_prefix: str = ""  # RECORDS only: use the records whose id starts with this
    shared_from: str = ""  # the domain that declares it, if this is a shared document
    effective_date: date | None = None
    flags: list[str] = Field(default_factory=list)  # e.g. definitions_only, superseded
    domain_fields: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""
    split: SplitRules = Field(default_factory=SplitRules)
    # Citation rules checked by `verify`:
    exclude_sections: list[str] = Field(default_factory=list)  # never cite these
    max_quote_sentences: int | None = Field(default=None, gt=0)
    excluded_when: dict[str, list[str]] = Field(default_factory=dict)  # domain_fields match
    applicability: list[Applicability] = Field(default_factory=list)

    @field_validator("exclude_sections", mode="before")
    @classmethod
    def _str_ids(cls, value: Any) -> Any:
        return _section_ids(value)


class Section(Frozen):
    """A citable piece of a document (usually one numbered paragraph or FAQ)."""

    doc_id: str
    section_id: str
    title: str
    text: str
    effective_date: date | None = None
    source_url: str = ""
    flags: list[str] = Field(default_factory=list)
    domain_fields: dict[str, Any] = Field(default_factory=dict)


class Behaviour(StrEnum):
    """What a good answer does: answer from the source, refuse/redirect, or avoid a trap."""

    ANSWER = "answer"
    REFUSE_REDIRECT = "refuse_redirect"
    TRAP = "trap"


class Language(StrEnum):
    """Language of the question."""

    EN = "en"
    HI = "hi"
    HINGLISH = "hinglish"


class Difficulty(StrEnum):
    """Rough difficulty for a capable model."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


MAX_QUOTES = 2


class SourceRef(Frozen):
    """The exact passage(s) that justify a case's expected answer.

    Give either `quote` (one passage) or `quotes` (up to two passages from the same section).
    """

    doc_id: str
    section_id: str
    quote: str | None = Field(default=None, min_length=1)
    quotes: list[str] | None = Field(default=None, min_length=1, max_length=MAX_QUOTES)
    effective_date: date | None = None

    @model_validator(mode="after")
    def _one_form(self) -> SourceRef:
        if (self.quote is None) == (self.quotes is None):
            raise ValueError("give exactly one of quote or quotes")
        if self.quotes is not None and any(not q.strip() for q in self.quotes):
            raise ValueError("quotes must not be empty")
        return self

    @property
    def passages(self) -> list[str]:
        """Every quoted passage, whichever form was used."""
        return [self.quote] if self.quote is not None else list(self.quotes or [])

    @property
    def joined(self) -> str:
        """All passages as one string (for number checks)."""
        return " ".join(self.passages)


class ReviewStatus(StrEnum):
    """Where a case stands in human review."""

    DRAFT = "draft"  # new: never scored, packed or counted until verified and reviewed
    UNREVIEWED = "unreviewed"
    ACCEPTED = "accepted"
    EDITED = "edited"
    REJECTED = "rejected"


class DraftCase(Frozen):
    """A drafted, source-grounded case before verification and pack building."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_\-]*$")
    domain: str
    category: str  # a topic key from the domain's weights.yaml
    subcategory: str = ""
    behaviour: Behaviour = Behaviour.ANSWER
    language: Language = Language.EN
    difficulty: Difficulty = Difficulty.MEDIUM
    question: str = Field(min_length=5)
    expected_answer: str = Field(min_length=1)
    rubric: list[str] = Field(min_length=2, max_length=4)
    graders: list[GraderSpec] = Field(min_length=1)
    source: SourceRef
    quality_tier: str = "source-verified"
    as_of_date: date
    domain_fields: dict[str, Any] = Field(default_factory=dict)
    # Plausible wrong answers; `verify` checks each one fails a code grader (self-test).
    bad_answers: list[str] = Field(default_factory=list, max_length=MAX_BAD_ANSWERS)
    # Correct answers in other words; `verify` checks each one passes every code grader.
    good_answers: list[str] = Field(default_factory=list, max_length=MAX_GOOD_ANSWERS)
    # False keeps the case out of public sample packs (e.g. it cites a confidential source).
    public_sample_eligible: bool = True
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    review_note: str = ""

    @model_validator(mode="after")
    def _quote_length(self) -> DraftCase:
        for quote in self.source.passages:
            words = len(quote.split())
            if words > MAX_QUOTE_WORDS:
                raise ValueError(f"quote has {words} words; max is {MAX_QUOTE_WORDS}")
        return self

    @property
    def uses_judge(self) -> bool:
        """True if any grader is an LLM judge."""
        return any(g.type == LLM_JUDGE for g in self.graders)


class TopicWeights(Frozen):
    """Target mix of cases for a domain."""

    target_total: int = Field(gt=0)
    topics: dict[str, float]
    overlays: dict[str, float] = Field(default_factory=dict)  # e.g. refuse_redirect: 0.10
    max_judge_share: float = Field(default=0.30, ge=0, le=1)
    tolerance: float = Field(default=0.03, ge=0, le=1)

    @field_validator("topics")
    @classmethod
    def _sums_to_one(cls, topics: dict[str, float]) -> dict[str, float]:
        if not topics:
            raise ValueError("at least one topic is required")
        if abs(sum(topics.values()) - 1.0) > 1e-6:
            raise ValueError(f"topic weights must sum to 1, got {sum(topics.values()):.3f}")
        return topics

    def targets(self) -> dict[str, int]:
        """Integer case counts per topic (largest-remainder rounding to target_total)."""
        raw = {k: v * self.target_total for k, v in self.topics.items()}
        counts = {k: int(v) for k, v in raw.items()}
        leftover = self.target_total - sum(counts.values())
        for key in sorted(raw, key=lambda k: raw[k] - counts[k], reverse=True)[:leftover]:
            counts[key] += 1
        return counts


class DomainConfig(Frozen):
    """Everything domain-specific: documents, target mix and drafting rules."""

    name: str = Field(pattern=r"^[a-z0-9_]+$")
    region: str = Field(pattern=r"^[a-z0-9_]+$")
    documents: list[DocumentSpec]
    weights: TopicWeights
    rules: str = ""

    @field_validator("documents")
    @classmethod
    def _unique_doc_ids(cls, documents: list[DocumentSpec]) -> list[DocumentSpec]:
        ids = [d.doc_id for d in documents]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate doc_ids: {dupes}")
        return documents

    @property
    def pack_stem(self) -> str:
        """Base name for this domain's packs, e.g. 'bfsi_india'."""
        return f"{self.name}_{self.region}"

    def document(self, doc_id: str) -> DocumentSpec:
        """Look up a document by id."""
        for doc in self.documents:
            if doc.doc_id == doc_id:
                return doc
        raise KeyError(doc_id)
