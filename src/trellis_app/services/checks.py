"""Ready-made checks: what there is, whether a choice makes sense, and adding it to cases."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import CheckCatalogue, ChosenCheck, ReadyCheck, ReadyChecks
from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.claims import ClaimCheck
from trellis_core.domain.enums import CheckCategory, Role
from trellis_core.domain.errors import PackValidationError
from trellis_core.ports.evaluation import Grader
from trellis_core.stats.categories import DEFAULTS

ORDER = "tool_order"  # its tools come from each case
SOURCES = "sources_retrieved"  # and so do its sources
NEAR_TOP = 3  # passages, unless the user sets another number


class CheckService:
    """Turns chosen checks from the catalogue into graders."""

    def __init__(
        self,
        catalogue: CheckCatalogue,
        build_grader: Callable[[GraderSpec], Grader],
        together: bool = True,
    ) -> None:
        """together: ask all AI checks of an answer in one request, not one request for each."""
        self._together = together
        self._catalogue = catalogue
        self._known = {c.id: c for c in catalogue.checks}
        self._build_grader = build_grader

    def all(self) -> ReadyChecks:
        """Every check and set, as shown to a user."""
        shown = set(ReadyCheck.model_fields)
        checks = [ReadyCheck(**c.model_dump(include=shown)) for c in self._catalogue.checks]
        return ReadyChecks(checks=checks, sets=self._catalogue.sets)

    def about(self, check: str) -> ReadyCheck:
        """A check by its id. One that was removed since a run keeps its id as its name."""
        if found := self._known.get(check):
            return found
        name = check.replace("_", " ")
        return ReadyCheck(
            id=check, name=name, metric="", about="", needs="", category=CheckCategory.POLICY
        )

    def verify(self, chosen: Iterable[ChosenCheck]) -> None:
        """Refuse a choice that can't work, in words a user understands."""
        seen = set()
        for choice in chosen:
            entry = self._known.get(choice.check)
            if entry is None:
                raise Invalid(f"there is no ready-made check called {choice.check}")
            if choice.check in seen:
                raise Invalid(f"{entry.name} is listed twice")
            seen.add(choice.check)
            if unknown := sorted(choice.settings.keys() - set(entry.settings)):
                raise Invalid(f"{entry.name} has no setting called {', '.join(unknown)}")
            if entry.grader == ORDER:
                continue
            try:
                extra = {"sources": ["any"]} if entry.grader == SOURCES else {}
                self._build_grader(self._spec(choice, extra))
            except PackValidationError as exc:
                raise Invalid(f"{entry.name}: {_in_words(exc)}") from None

    def add_to(self, cases: Sequence[TestCase], chosen: Sequence[ChosenCheck]) -> list[TestCase]:
        """The cases with these checks behind their own. Marked, so they can be told apart."""
        return [
            case.model_copy(update={"graders": [*case.graders, *self._specs(case, chosen)]})
            for case in cases
        ]

    def _specs(self, case: TestCase, chosen: Sequence[ChosenCheck]) -> list[GraderSpec]:
        specs = []
        asked = [c for c in chosen if self._known[c.check].ai and self._fits(case, c)]
        role = next((c.settings["role"] for c in asked if "role" in c.settings), "")
        for choice in chosen:
            extra: dict[str, Any] = {}
            entry = self._known[choice.check]
            if entry.ai:
                if choice not in asked:
                    continue
                if self._together and len(asked) > 1:
                    extra["together"] = [self._known[c.check].params["check"] for c in asked]
                    extra |= {"role": role} if role else {}
            elif entry.grader == SOURCES:
                sources = [s for g in case.graders if g.type == SOURCES and not g.check
                           for s in g.params["sources"]]  # fmt: skip
                if not sources:
                    continue
                extra = {"sources": sources, "top": choice.settings.get("top") or NEAR_TOP}
            elif entry.grader == ORDER:
                wanted = [
                    g.params["tool"]
                    for g in case.graders
                    if g.type == "tool_called" and not g.check
                ]
                if len(wanted) < 2:
                    continue
                extra["tools"] = wanted
            specs.append(self._spec(choice, extra))
        return specs

    def _fits(self, case: TestCase, choice: ChosenCheck) -> bool:
        """Whether a case has what an AI check looks at, as far as is known before the answer."""
        match self._known[choice.check].params["check"]:
            case ClaimCheck.ENOUGH:
                return bool(case.metadata.get("expected_answer"))
            case ClaimCheck.MEMORY:
                said = sum(m.role is Role.USER for m in case.messages())
                return said + len(case.follow_ups) > 1
        return True

    def requests(self, cases: Iterable[TestCase], chosen: Sequence[ChosenCheck]) -> int:
        """What the AI checks ask of the grader, for one answer to each case."""
        each = (sum(self._known[s.check].ai for s in self._specs(c, chosen)) for c in cases)
        return sum(min(n, 1) if self._together else n for n in each)

    def ai_names(self, chosen: Iterable[ChosenCheck]) -> list[str]:
        """The chosen checks that need the AI grader."""
        return [self._known[c.check].name for c in chosen if self._known[c.check].ai]

    def _spec(self, choice: ChosenCheck, extra: dict[str, Any]) -> GraderSpec:
        entry = self._known[choice.check]
        return GraderSpec(
            type=entry.grader,
            params={**choice.settings, **entry.params, **extra},
            optional=not choice.counts,
            category=None if entry.category is DEFAULTS.get(entry.grader) else entry.category,
            check=entry.id,
        )


def _in_words(error: PackValidationError) -> str:
    """The problem without the names of code around it."""
    text = str(error).split("': ", 1)[-1]
    problems = [p.split("Value error, ")[-1].removeprefix(": ") for p in text.split("; ")]
    return "; ".join(problems)
