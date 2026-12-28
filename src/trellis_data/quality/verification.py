"""Pure verification rules for draft cases. No I/O: callers pass sections and config."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Any, Protocol

from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_data.domain.models import (
    CONFIDENTIAL,
    LLM_JUDGE,
    MAX_QUOTE_WORDS,
    DomainConfig,
    DraftCase,
    Section,
)
from trellis_data.domain.text import (
    looks_clean,
    numbers_in,
    quote_in,
    sentence_count,
    similarity,
    word_count,
)
from trellis_data.packs.packing import to_test_case

OCR_FLAG = "ocr_text"
DEFINITIONS_ONLY = "definitions_only"
NEAR_DUPLICATE = 0.8
LITERAL_GRADERS = frozenset({"contains_any", "contains_all", "not_contains"})
# Regex syntax that never belongs in a literal substring: alternation, groups, classes,
# escapes like \b \s \d, wildcards and anchors.
_REGEX_SYNTAX = re.compile(r"[|()\[\]]|\\[bBsSdDwW]|\.[*+]|^\^|\$$")


def regex_like(value: str) -> bool:
    """True if a literal grader value looks like a regex (it would only ever match itself)."""
    return bool(_REGEX_SYNTAX.search(value))


class CaseGrader(Protocol):
    """Runs one code grader on an answer. Implemented outside trellis_data (by trellis_cli)."""

    def grade(self, case: TestCase, answer: str, grader: GraderSpec) -> bool | None:
        """True/False for a code grader; None if it is not a code grader (llm_judge)."""
        ...


class Severity(StrEnum):
    """How serious an issue is. Errors fail the command."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Issue:
    """One finding, about one case or about the whole set (case_id '*')."""

    case_id: str
    check: str
    message: str
    severity: Severity = Severity.ERROR


def case_value(case: DraftCase, field: str) -> Any:
    """A DraftCase attribute, or else a domain_fields entry."""
    if field in DraftCase.model_fields:
        return getattr(case, field)
    return case.domain_fields.get(field)


def _as_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


# ---------------------------------------------------------------- draft-check (structure)


def check_structure(
    cases: Sequence[DraftCase], domain: DomainConfig, grader_names: frozenset[str] | None
) -> list[Issue]:
    """Schema-level checks that need no sources: ids, topics, graders, judge share."""
    issues: list[Issue] = []
    for case_id, count in Counter(c.id for c in cases).items():
        if count > 1:
            issues.append(Issue(case_id, "unique_id", f"id used {count} times"))
    for case in cases:
        if case.domain != domain.name:
            issues.append(Issue(case.id, "domain", f"domain is {case.domain!r}"))
        if case.category not in domain.weights.topics:
            issues.append(Issue(case.id, "topic", f"unknown topic {case.category!r}"))
        for grader in case.graders:
            if grader_names is not None and grader.type not in grader_names:
                issues.append(Issue(case.id, "grader_type", f"unknown grader {grader.type!r}"))
            if grader.type in LITERAL_GRADERS:
                for value in grader.params.get("values", []):
                    if regex_like(str(value)):
                        issues.append(
                            Issue(
                                case.id,
                                "literal_regex",
                                f"{grader.type} value {value!r} looks like a regex; "
                                "values are matched literally, use regex_match/regex_absent",
                            )
                        )
            if grader.type == LLM_JUDGE and not str(grader.params.get("rubric", "")).strip():
                issues.append(Issue(case.id, "judge_rubric", "llm_judge needs params.rubric"))
    if cases:
        share = sum(c.uses_judge for c in cases) / len(cases)
        limit = domain.weights.max_judge_share
        if share > limit:
            issues.append(
                Issue("*", "judge_share", f"{share:.0%} of cases use llm_judge (max {limit:.0%})")
            )
    return issues


# ---------------------------------------------------------------- verify (against sources)


def check_sources(
    cases: Sequence[DraftCase], domain: DomainConfig, sections: Mapping[tuple[str, str], Section]
) -> list[Issue]:
    """Per-case checks against the cited section and the document's citation rules."""
    docs = {d.doc_id: d for d in domain.documents}
    issues: list[Issue] = []
    for case in cases:
        src = case.source
        doc = docs.get(src.doc_id)
        section = sections.get((src.doc_id, src.section_id))
        if doc is None or section is None:
            issues.append(
                Issue(case.id, "section_exists", f"{src.doc_id} §{src.section_id} not found")
            )
            continue
        cite = f"{src.doc_id} §{src.section_id}"
        if src.section_id in doc.exclude_sections:
            issues.append(Issue(case.id, "excluded_section", f"{cite} is on the exclude list"))
        if CONFIDENTIAL in doc.flags and case.public_sample_eligible:
            issues.append(
                Issue(
                    case.id,
                    "public_sample",
                    f"{src.doc_id} is confidential: set public_sample_eligible: false",
                )
            )
        if DEFINITIONS_ONLY in doc.flags and "definition" not in case.subcategory.lower():
            issues.append(
                Issue(case.id, "definitions_only", f"{src.doc_id} may only back definitions")
            )
        for n, quote in enumerate(src.passages, 1):
            label = f"quote {n}" if len(src.passages) > 1 else "quote"
            if not quote_in(quote, section.text):
                issues.append(Issue(case.id, "quote_verbatim", f"{label} not found in {cite}"))
            if word_count(quote) > MAX_QUOTE_WORDS:
                issues.append(
                    Issue(case.id, "quote_length", f"{label} over {MAX_QUOTE_WORDS} words")
                )
            if doc.max_quote_sentences and sentence_count(quote) > doc.max_quote_sentences:
                issues.append(
                    Issue(
                        case.id,
                        "quote_sentences",
                        f"{src.doc_id} quotes are limited to {doc.max_quote_sentences} sentences",
                    )
                )
            if OCR_FLAG in doc.flags and not looks_clean(quote):
                issues.append(Issue(case.id, "quote_clean", f"{label} contains OCR debris"))
        missing = numbers_in(case.expected_answer) - numbers_in(src.joined)
        if missing:
            issues.append(
                Issue(case.id, "numbers_in_quote", f"numbers not in quote: {sorted(missing)}")
            )
        for key, values in doc.excluded_when.items():
            if str(case_value(case, key)) in values:
                issues.append(
                    Issue(
                        case.id,
                        "excluded_when",
                        f"{src.doc_id} must not be cited when {key}={case_value(case, key)}",
                    )
                )
        issues.extend(_applicability(case, doc.applicability, cite))
        if doc.effective_date and src.effective_date and src.effective_date != doc.effective_date:
            issues.append(
                Issue(
                    case.id,
                    "effective_date",
                    f"source date {src.effective_date} != document {doc.effective_date}",
                    Severity.WARNING,
                )
            )
    return issues


def _applicability(case: DraftCase, rules: Iterable[Any], cite: str) -> list[Issue]:
    issues: list[Issue] = []
    for rule in rules:
        if not rule.covers(case.source.section_id):
            continue
        when = _as_date(case_value(case, rule.field))
        if when is None:
            issues.append(
                Issue(case.id, "applicability", f"{cite} needs domain_fields.{rule.field} (a date)")
            )
        elif (rule.from_date and when < rule.from_date) or (rule.until and when > rule.until):
            window = f"{rule.from_date or '…'} to {rule.until or '…'}"
            issues.append(
                Issue(
                    case.id,
                    "applicability",
                    f"{cite} applies for {rule.field} {window}; case has {when}",
                )
            )
    return issues


# ---------------------------------------------------------------- self-test (graders vs answers)


def _code_graders(case: DraftCase) -> list[GraderSpec]:
    return [g for g in case.graders if g.type != LLM_JUDGE]


def _describe(grader: GraderSpec) -> str:
    params = ", ".join(f"{k}={v!r}" for k, v in grader.params.items())
    text = f"{grader.type}({params})" if params else grader.type
    return text if len(text) <= 90 else text[:87] + "..."


def check_self_test(cases: Sequence[DraftCase], grader: CaseGrader) -> list[Issue]:
    """Run every code grader against the key, the good answers and the bad answers.

    - The key and each good answer must pass every code grader.
    - Each bad answer must fail at least one code grader.
    - Optional graders only need to pass the key; they can't catch a bad answer.

    A good answer that fails, or a bad answer that passes, is tolerated only when the case
    also has an llm_judge grader (reported as a warning so it stays visible).
    """
    issues: list[Issue] = []
    for case in cases:
        every = _code_graders(case)
        code = [g for g in every if not g.optional]
        if not code:
            issues.append(Issue(case.id, "code_grader_missing", "needs a required code grader"))
            continue
        test_case = to_test_case(case)
        soft = Severity.WARNING if case.uses_judge else Severity.ERROR
        note = " (left to llm_judge)" if case.uses_judge else ""
        for spec in every:
            if grader.grade(test_case, case.expected_answer, spec) is False:
                issues.append(
                    Issue(case.id, "self_test_key", f"expected_answer fails {_describe(spec)}")
                )
        if not case.good_answers:
            issues.append(Issue(case.id, "good_answers_missing", "add 1-2 good_answers"))
        for n, good in enumerate(case.good_answers, 1):
            for spec in code:
                if grader.grade(test_case, good, spec) is False:
                    issues.append(
                        Issue(
                            case.id,
                            "self_test_good",
                            f"good answer {n} fails {_describe(spec)}{note}",
                            soft,
                        )
                    )
        if not case.bad_answers:
            issues.append(Issue(case.id, "bad_answers_missing", "add 1-2 bad_answers"))
        for n, bad in enumerate(case.bad_answers, 1):
            if any(grader.grade(test_case, bad, spec) is False for spec in code):
                continue
            issues.append(
                Issue(
                    case.id, "self_test_bad", f"bad answer {n} passes all code graders{note}", soft
                )
            )
    good_total = sum(len(c.good_answers) for c in cases)
    bad_total = sum(len(c.bad_answers) for c in cases)
    good_failed = len(
        {(i.case_id, i.message.split(" fails")[0]) for i in issues if i.check == "self_test_good"}
    )
    slipped = sum(1 for i in issues if i.check == "self_test_bad")
    issues.append(
        Issue(
            "*",
            "self_test",
            f"{len(cases)} keys, {good_total} good and {bad_total} bad answers run against code "
            f"graders; {good_total - good_failed} good answers pass, "
            f"{bad_total - slipped} bad answers caught",
            Severity.INFO,
        )
    )
    return issues


def check_duplicates(cases: Sequence[DraftCase], threshold: float = NEAR_DUPLICATE) -> list[Issue]:
    """Flag pairs of near-identical questions (word 3-shingle Jaccard)."""
    issues: list[Issue] = []
    for i, a in enumerate(cases):
        for b in cases[i + 1 :]:
            score = similarity(a.question, b.question)
            if score >= threshold:
                issues.append(Issue(b.id, "near_duplicate", f"{score:.2f} similar to {a.id}"))
    return issues


@dataclass(frozen=True)
class MixRow:
    """Actual vs target share for one topic or overlay."""

    name: str
    count: int
    share: float
    target: float
    within: bool
    enforced: bool = True  # False for topic rows of a partial batch


def overlay_matches(case: DraftCase, key: str) -> bool:
    """Overlay keys look like 'language=hi|hinglish'."""
    field, _, values = key.partition("=")
    return str(case_value(case, field.strip())) in {v.strip() for v in values.split("|")}


def check_mix(cases: Sequence[DraftCase], domain: DomainConfig) -> tuple[list[MixRow], list[Issue]]:
    """Overlay shares are checked on any batch; topic shares only once all topics exist."""
    weights = domain.weights
    total = len(cases)
    rows: list[MixRow] = []
    issues: list[Issue] = []
    if not total:
        return rows, issues
    for key, target in weights.overlays.items():
        count = sum(overlay_matches(c, key) for c in cases)
        share = count / total
        within = abs(share - target) <= weights.tolerance
        rows.append(MixRow(key, count, share, target, within))
        if not within:
            issues.append(Issue("*", "overlay_mix", f"{key}: {share:.0%} vs target {target:.0%}"))
    topic_counts = Counter(c.category for c in cases)
    complete = set(topic_counts) >= set(weights.topics)
    for topic, target in weights.topics.items():
        share = topic_counts.get(topic, 0) / total
        within = abs(share - target) <= weights.tolerance
        rows.append(
            MixRow(f"topic={topic}", topic_counts.get(topic, 0), share, target, within, complete)
        )
        if complete and not within:
            issues.append(Issue("*", "topic_mix", f"{topic}: {share:.0%} vs target {target:.0%}"))
    if not complete:
        present = ", ".join(sorted(topic_counts))
        issues.append(
            Issue(
                "*",
                "topic_mix",
                f"partial batch ({present}); topic shares not enforced",
                Severity.INFO,
            )
        )
    return rows, issues


@dataclass(frozen=True)
class VerificationReport:
    """Everything `verify` found, ready to render."""

    domain: str
    cases: int
    issues: list[Issue]
    mix: list[MixRow]
    by_check: dict[str, int] = field(default_factory=dict)
    cited_documents: dict[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        """Error-level issues only."""
        return [i for i in self.issues if i.severity is Severity.ERROR]

    @property
    def failing_cases(self) -> set[str]:
        """Ids of cases with at least one error."""
        return {i.case_id for i in self.errors if i.case_id != "*"}

    @property
    def ok(self) -> bool:
        """True if there are no errors."""
        return not self.errors
