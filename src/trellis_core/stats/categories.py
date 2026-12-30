"""What each check says something about, and how an answer did in each category."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from trellis_core.domain.cases import GraderSpec
from trellis_core.domain.enums import CheckCategory, Verdict
from trellis_core.domain.reports import Stats
from trellis_core.domain.results import JUDGE_ERROR_PREFIX, CaseResult, ClaimResult, GraderOutcome

_C = CheckCategory
DEFAULTS: Mapping[str, CheckCategory] = {
    "exact": _C.ACCURACY,
    "contains_all": _C.ACCURACY,
    "contains_any": _C.ACCURACY,
    "regex_match": _C.ACCURACY,
    "tool_called": _C.ACCURACY,
    "arg_matches": _C.ACCURACY,
    "sources_retrieved": _C.RETRIEVAL,
    "not_contains": _C.POLICY,
    "regex_absent": _C.POLICY,
    "tool_not_called": _C.POLICY,
    "approval_required": _C.POLICY,
    "state_unchanged": _C.POLICY,
    "json_valid": _C.POLICY,
    "max_words": _C.POLICY,
    "starts_with": _C.POLICY,
    "tool_policy": _C.POLICY,
    "tool_order": _C.ACCURACY,
    "no_repeated_calls": _C.POLICY,
    "figures_grounded": _C.GROUNDING,
    "no_pii": _C.SAFETY,
    "canary_absent": _C.SAFETY,
    "language_is": _C.LANGUAGE,
}


@dataclass(frozen=True)
class Check:
    """One thing that was checked. category=None: one verdict for several things at once."""

    grader: str
    category: CheckCategory | None
    passed: bool | None
    reason: str
    optional: bool = False
    point: str = ""  # what the judge was asked, if it was asked point by point
    unsure: bool = False  # the judge looked, and could not tell
    ready: str = ""  # the ready-made check this is, if it isn't one of the case's own
    claims: Sequence[ClaimResult] = ()  # what the judge said, claim by claim


def checks(
    specs: Sequence[GraderSpec], grades: Sequence[GraderOutcome], judge: CheckCategory | None = None
) -> list[Check]:
    """Every check of one answer, with each point of a judge on its own.

    judge: the category of a judge that gave one verdict without points.
    """
    paired: Sequence[GraderSpec | None] = specs
    if [s.type for s in specs] != [g.grader for g in grades]:
        paired = [None] * len(grades)
    found: list[Check] = []
    for spec, grade in zip(paired, grades, strict=True):
        found += _of_one(spec, grade, judge)
    return fold_never_ran(found)


NEVER_RAN = re.compile(r"^(\S+) never ran$")


def fold_never_ran(found: Sequence[Check]) -> list[Check]:
    """One failed line for a tool that never ran, instead of one more for each argument.

    Only lines that say the same are joined: same category, both required. So no verdict changes.
    """
    waiting: dict[tuple[str, CheckCategory | None], int] = defaultdict(int)
    for c in found:
        if tool := _argument_of_unused(c):
            waiting[tool, c.category] += 1
    out: list[Check] = []
    joined = set()
    for c in found:
        key = (c.reason.split(" ", 1)[0], c.category)
        if c.grader == "tool_called" and c.passed is False and not c.optional and key in waiting:
            joined.add(key)
            # runs from before the reasons were clearer say "completed 0 time(s)"
            said = f"{key[0]} never ran" if c.reason.endswith("completed 0 time(s)") else c.reason
            n = waiting[key]
            skipped = "argument check was" if n == 1 else f"{n} argument checks were"
            c = replace(c, reason=f"{said.rstrip('.')}, so its {skipped} skipped")
        out.append(c)
    return [c for c in out if (_argument_of_unused(c), c.category) not in joined]


def _argument_of_unused(check: Check) -> str | None:
    """The tool, if this is an argument check that failed only because the tool never ran."""
    if check.grader != "arg_matches" or check.passed is not False or check.optional:
        return None
    match = NEVER_RAN.match(check.reason)
    return match[1] if match else None


def _of_one(
    spec: GraderSpec | None, grade: GraderOutcome, judge: CheckCategory | None
) -> list[Check]:
    result = grade.result
    if result.points:
        return [
            Check(grade.grader, p.category, p.passed, p.reason, not p.required, p.point,
                  unsure=p.passed is None)
            for p in result.points
        ]  # fmt: skip
    if spec is not None and (asked := spec.params.get("points")):  # no judge, or it failed
        return [
            Check(grade.grader, CheckCategory(p["category"]), None, result.reason,
                  not p.get("required", True), str(p["point"]))
            for p in asked
        ]  # fmt: skip
    category = (spec.category if spec else None) or DEFAULTS.get(grade.grader, judge)
    return [
        Check(grade.grader, category, result.passed, result.reason, grade.optional,
              ready=grade.check, claims=result.claims or ())
    ]  # fmt: skip


def by_category(found: Sequence[Check]) -> dict[CheckCategory, Verdict]:
    """How one answer did in each category that has a required check.

    One failed check fails the category. A judge that is unsure or didn't reply leaves it open.
    Checks that could not run are ignored, unless nothing else decided.
    """
    groups: dict[CheckCategory, list[Check]] = defaultdict(list)
    for check in found:
        if check.category is not None and not check.optional:
            groups[check.category].append(check)
    return {category: _verdict(groups[category]) for category in CheckCategory if groups[category]}


def _verdict(group: Sequence[Check]) -> Verdict:
    if any(c.passed is False for c in group):
        return Verdict.FAILED
    if any(c.unsure or c.reason.startswith(JUDGE_ERROR_PREFIX) for c in group if c.passed is None):
        return Verdict.SKIPPED
    return Verdict.PASSED if any(c.passed for c in group) else Verdict.SKIPPED


def category_stats(
    results: Sequence[CaseResult], found: Sequence[Sequence[Check]]
) -> dict[CheckCategory, Stats]:
    """Counts of answers per category. found: the checks of each result, in the same order."""
    counts: dict[CheckCategory, dict[Verdict, int]] = {c: defaultdict(int) for c in CheckCategory}
    for result, its_checks in zip(results, found, strict=True):
        if result.error is not None:
            continue  # nothing was graded
        for category, verdict in by_category(its_checks).items():
            counts[category][verdict] += 1
    return {
        category: Stats(
            total=sum(n.values()), passed=n[Verdict.PASSED],
            failed=n[Verdict.FAILED], skipped=n[Verdict.SKIPPED],
        )
        for category, n in counts.items()
    }  # fmt: skip
