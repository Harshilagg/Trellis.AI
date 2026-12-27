"""Closed vocabularies used across the domain (no magic strings)."""

from enum import StrEnum

from trellis_core.enums import Category, Role

__all__ = ["Category", "Role", "Verdict"]


class Verdict(StrEnum):
    """Outcome of a case or grader, for display and comparison."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"
