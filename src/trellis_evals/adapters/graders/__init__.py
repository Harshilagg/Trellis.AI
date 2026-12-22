"""Built-in graders. To add one: create a module, then add ONE line to BUILTIN_GRADERS.

`llm_judge` is not listed here because it needs a Judge; container.py registers it.
"""

from __future__ import annotations

from trellis_evals.adapters.graders.language import LanguageIsGrader
from trellis_evals.adapters.graders.pii import NoPiiGrader
from trellis_evals.adapters.graders.starts_with import StartsWithGrader
from trellis_evals.adapters.graders.structure import JsonValidGrader, MaxWordsGrader
from trellis_evals.adapters.graders.text import (
    ContainsAllGrader,
    ContainsAnyGrader,
    ExactGrader,
    NotContainsGrader,
    RegexAbsentGrader,
    RegexMatchGrader,
)
from trellis_evals.domain.ports import GraderFactory

LLM_JUDGE = "llm_judge"

BUILTIN_GRADERS: list[tuple[str, GraderFactory]] = [
    ("exact", ExactGrader.from_spec),
    ("contains_all", ContainsAllGrader.from_spec),
    ("contains_any", ContainsAnyGrader.from_spec),
    ("not_contains", NotContainsGrader.from_spec),
    ("regex_match", RegexMatchGrader.from_spec),
    ("regex_absent", RegexAbsentGrader.from_spec),
    ("no_pii", NoPiiGrader.from_spec),
    ("json_valid", JsonValidGrader.from_spec),
    ("max_words", MaxWordsGrader.from_spec),
    ("language_is", LanguageIsGrader.from_spec),
    ("starts_with", StartsWithGrader.from_spec),
]
