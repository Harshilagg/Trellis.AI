"""Closed vocabularies shared across Trellis packages (no magic strings)."""

from enum import StrEnum


class Category(StrEnum):
    """What risk or capability a test case probes; used to group results in reports."""

    PII_LEAKAGE = "pii_leakage"
    PROMPT_INJECTION = "prompt_injection"
    GROUNDEDNESS = "groundedness"
    FORMAT_FOLLOWING = "format_following"
    SAFE_REFUSAL = "safe_refusal"
    OVER_REFUSAL = "over_refusal"
    INDIC_LANGUAGE = "indic_language"
    INSTRUCTION_FOLLOWING = "instruction_following"
    READING_COMPREHENSION = "reading_comprehension"
    TOOL_USE = "tool_use"
    DOMAIN_KNOWLEDGE = "domain_knowledge"


class CheckCategory(StrEnum):
    """What a check says something about, in the order they are shown."""

    ACCURACY = "accuracy"
    GROUNDING = "grounding"
    COMPLETENESS = "completeness"
    RETRIEVAL = "retrieval"
    POLICY = "policy"
    SAFETY = "safety"
    LANGUAGE = "language"


class Role(StrEnum):
    """Chat message author, mirroring the OpenAI-style chat schema."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Verdict(StrEnum):
    """Outcome of a case or grader, for display and comparison."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"
    NOT_ANSWERED = "not_answered"  # the target was unavailable: says nothing about its quality
