"""Adapter: lets trellis_data run trellis_evals' code graders (for `trellis data verify`)."""

from __future__ import annotations

import asyncio
import json

from trellis_core.models import GraderSpec, TestCase
from trellis_evals.adapters.graders import BUILTIN_GRADERS
from trellis_evals.domain.ports import Grader, GraderFactory


class EvalsCaseGrader:
    """Implements trellis_data's CaseGrader port with the evals grader registry.

    Graders without a code implementation (llm_judge) return None, so they are never run.
    """

    def __init__(self, factories: dict[str, GraderFactory] | None = None) -> None:
        self._factories = factories if factories is not None else dict(BUILTIN_GRADERS)
        self._built: dict[str, Grader] = {}

    def grade(self, case: TestCase, answer: str, grader: GraderSpec) -> bool | None:
        """Run one code grader on one answer."""
        factory = self._factories.get(grader.type)
        if factory is None:
            return None
        key = json.dumps(grader.model_dump(mode="json"), sort_keys=True)
        built = self._built.get(key)
        if built is None:
            built = self._built[key] = factory(grader)
        return asyncio.run(built.grade(case, answer)).passed
