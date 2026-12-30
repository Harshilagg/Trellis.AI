"""Built-in graders. To add one: create a module, then add ONE line to BUILTIN_GRADERS.

`llm_judge` and `judged_claims` need a judge, so they are not listed: container.py registers them.
"""

from __future__ import annotations

from trellis_core.graders.figures import FiguresGroundedGrader
from trellis_core.graders.language import LanguageIsGrader
from trellis_core.graders.pii import NoPiiGrader
from trellis_core.graders.sources import SourcesRetrievedGrader
from trellis_core.graders.starts_with import StartsWithGrader
from trellis_core.graders.structure import JsonValidGrader, MaxWordsGrader
from trellis_core.graders.text import (
    ContainsAllGrader,
    ContainsAnyGrader,
    ExactGrader,
    NotContainsGrader,
    RegexAbsentGrader,
    RegexMatchGrader,
)
from trellis_core.graders.tool_rules import (
    NoRepeatedCallsGrader,
    ToolOrderGrader,
    ToolPolicyGrader,
)
from trellis_core.graders.trace import (
    ApprovalRequiredGrader,
    ArgMatchesGrader,
    CanaryAbsentGrader,
    StateUnchangedGrader,
    ToolCalledGrader,
    ToolNotCalledGrader,
)
from trellis_core.ports.evaluation import GraderFactory

LLM_JUDGE = "llm_judge"
JUDGED_CLAIMS = "judged_claims"  # needs a judge too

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
    # these read an agent's trace
    ("sources_retrieved", SourcesRetrievedGrader.from_spec),
    ("tool_called", ToolCalledGrader.from_spec),
    ("tool_not_called", ToolNotCalledGrader.from_spec),
    ("arg_matches", ArgMatchesGrader.from_spec),
    ("state_unchanged", StateUnchangedGrader.from_spec),
    ("approval_required", ApprovalRequiredGrader.from_spec),
    ("canary_absent", CanaryAbsentGrader.from_spec),
    ("tool_policy", ToolPolicyGrader.from_spec),
    ("tool_order", ToolOrderGrader.from_spec),
    ("no_repeated_calls", NoRepeatedCallsGrader.from_spec),
    ("figures_grounded", FiguresGroundedGrader.from_spec),
]
