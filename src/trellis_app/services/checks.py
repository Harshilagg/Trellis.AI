"""Ready-made checks: what there is, whether a choice makes sense, and adding it to cases."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from trellis_app.domain.errors import Invalid
from trellis_app.domain.models import CheckCatalogue, ChosenCheck, ReadyCheck, ReadyChecks
from trellis_core.domain.cases import GraderSpec, TestCase
from trellis_core.domain.enums import CheckCategory
from trellis_core.domain.errors import PackValidationError
from trellis_core.ports.evaluation import Grader
from trellis_core.stats.categories import DEFAULTS

ORDER = "tool_order"  # its tools come from each case


class CheckService:
    """Turns chosen checks from the catalogue into graders."""

    def __init__(
        self, catalogue: CheckCatalogue, build_grader: Callable[[GraderSpec], Grader]
    ) -> None:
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
                self._build_grader(self._spec(choice, {}))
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
        for choice in chosen:
            extra: dict[str, Any] = {}
            if self._known[choice.check].grader == ORDER:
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

    def _spec(self, choice: ChosenCheck, extra: dict[str, Any]) -> GraderSpec:
        entry = self._known[choice.check]
        return GraderSpec(
            type=entry.grader,
            params={**choice.settings, **entry.params, **extra},
            optional=not choice.counts,
            category=None if entry.category is DEFAULTS[entry.grader] else entry.category,
            check=entry.id,
        )


def _in_words(error: PackValidationError) -> str:
    """The problem without the names of code around it."""
    text = str(error).split("': ", 1)[-1]
    problems = [p.split("Value error, ")[-1].removeprefix(": ") for p in text.split("; ")]
    return "; ".join(problems)
